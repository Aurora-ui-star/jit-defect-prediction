"""训练任务队列：入队、领取、回收与并发上限。

线程模式（默认）下 `enqueue_job` 只登记一行任务用于观测，真正执行仍由 API 线程完成；
队列模式下 API 只入队，`train_worker` 进程领取后调用 `execute_batch`。
两种模式共用同一张表，前端轮询接口不变。
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.models.training_job import TrainingJob
from app.services import training_batches

logger = logging.getLogger(__name__)

JOB_PENDING = "PENDING"
JOB_RUNNING = "RUNNING"
JOB_SUCCEEDED = "SUCCEEDED"
JOB_FAILED = "FAILED"
ACTIVE_STATUSES = (JOB_PENDING, JOB_RUNNING)

LEASE_SECONDS = 300.0
MAX_ATTEMPTS = 3


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def active_job_counts(session: Session, owner_id: int | None) -> tuple[int, int]:
    """返回 (该账号活动任务数, 全库活动任务数)。"""
    total = int(
        session.scalar(
            select(func.count())
            .select_from(TrainingJob)
            .where(TrainingJob.status.in_(ACTIVE_STATUSES))
        )
        or 0
    )
    mine = 0
    if owner_id is not None:
        mine = int(
            session.scalar(
                select(func.count())
                .select_from(TrainingJob)
                .where(
                    TrainingJob.status.in_(ACTIVE_STATUSES),
                    TrainingJob.owner_id == owner_id,
                )
            )
            or 0
        )
    return mine, total


def check_concurrency(session: Session, owner_id: int | None) -> None:
    """超出并发上限时抛 409，避免一个人把机器占满。"""
    settings = get_settings()
    mine, total = active_job_counts(session, owner_id)
    if owner_id is not None and mine >= settings.training_max_per_owner:
        raise ApiError(
            ErrorCode.TRAINING_CONCURRENCY_LIMIT,
            f"你已有 {mine} 个训练任务在跑，请等其中一个结束",
        )
    if total >= settings.training_max_concurrent:
        raise ApiError(
            ErrorCode.TRAINING_CONCURRENCY_LIMIT,
            f"当前共有 {total} 个训练任务在跑，请稍后再试",
        )


def enqueue_job(
    session: Session,
    *,
    batch_id: str,
    kind: str,
    owner_id: int | None,
    repository_id: int | None = None,
    dataset_id: int | None = None,
    payload: dict | None = None,
) -> TrainingJob:
    """登记一条训练任务；返回刚写入的行。"""
    job = TrainingJob(
        batch_id=batch_id,
        kind=kind,
        status=JOB_PENDING,
        owner_id=owner_id,
        repository_id=repository_id,
        dataset_id=dataset_id,
        payload=payload,
    )
    session.add(job)
    session.flush()
    return job


def claim_job(
    session: Session, *, executor_id: str, now: datetime | None = None
) -> TrainingJob | None:
    """原子领取最早的 PENDING 任务；并发时只有一个人能改成功。"""
    moment = now or _now()
    for _ in range(5):
        candidate = session.scalar(
            select(TrainingJob.id)
            .where(TrainingJob.status == JOB_PENDING)
            .order_by(TrainingJob.created_at, TrainingJob.id)
            .limit(1)
        )
        if candidate is None:
            return None
        result = session.execute(
            update(TrainingJob)
            .where(TrainingJob.id == candidate, TrainingJob.status == JOB_PENDING)
            .values(
                status=JOB_RUNNING,
                executor_id=executor_id,
                lease_until=moment + timedelta(seconds=LEASE_SECONDS),
                attempts=TrainingJob.attempts + 1,
                started_at=moment,
            )
        )
        session.commit()
        if int(result.rowcount or 0) == 1:
            return session.get(TrainingJob, candidate)
    return None


def finish_job(
    session: Session,
    job: TrainingJob,
    *,
    ok: bool,
    error: str | None = None,
) -> None:
    """标记任务结束并释放租约。"""
    job.status = JOB_SUCCEEDED if ok else JOB_FAILED
    job.error = error[:500] if error else None
    job.finished_at = _now()
    job.executor_id = None
    job.lease_until = None
    session.commit()


def recover_expired_jobs(session: Session, *, now: datetime | None = None) -> int:
    """回收租约过期的 RUNNING 任务：重试用尽判失败，否则回队列。"""
    moment = now or _now()
    expired = list(
        session.scalars(
            select(TrainingJob).where(
                TrainingJob.status == JOB_RUNNING,
                or_(TrainingJob.lease_until.is_(None), TrainingJob.lease_until < moment),
            )
        )
    )
    for job in expired:
        job.status = JOB_FAILED if job.attempts >= MAX_ATTEMPTS else JOB_PENDING
        job.executor_id = None
        job.lease_until = None
        if job.status == JOB_FAILED:
            job.finished_at = moment
            job.error = job.error or "执行器失联，任务被判失败"
    session.commit()
    return len(expired)


def run_pending_once(session: Session, *, executor_id: str) -> bool:
    """领取并执行一个任务；没有任务返回 False。"""
    job = claim_job(session, executor_id=executor_id)
    if job is None:
        return False
    try:
        if job.kind != "repo" or job.repository_id is None:
            raise RuntimeError(f"暂不支持的任务类型：{job.kind}")
        training_batches.execute_batch(session, job.batch_id)
    except Exception as exc:  # noqa: BLE001 - 单个任务失败不能拖垮执行器
        logger.exception("训练任务 %s 执行失败", job.batch_id)
        session.rollback()
        finish_job(session, job, ok=False, error=str(exc))
        return True
    finish_job(session, job, ok=True)
    return True


def run_forever(*, executor_id: str, poll_seconds: float = 5.0) -> None:  # pragma: no cover
    """执行器主循环：回收过期任务 + 领取执行。"""
    from app.db.session import SessionLocal

    logger.info("训练执行器启动：executor=%s，轮询 %.1fs", executor_id, poll_seconds)
    while True:
        with SessionLocal() as session:
            recover_expired_jobs(session)
            worked = run_pending_once(session, executor_id=executor_id)
        if not worked:
            time.sleep(poll_seconds)
