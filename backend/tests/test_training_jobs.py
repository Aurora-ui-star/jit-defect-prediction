"""训练任务队列（P2）：入队、领取、租约回收与并发上限。

全部用 SQLite 内存库 + 直接调用服务函数，不启动执行器进程，也不真的训练模型。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.repository import Repository, TaskStatus
from app.models.training_job import TrainingJob
from app.models.user import User
from app.services import training_jobs


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _owner(session: Session, username: str = "queue-user") -> User:
    user = User(username=username, password_hash="x", display_name=username)
    session.add(user)
    session.flush()
    return user


def _repository(session: Session, owner: User, url: str = "https://github.com/a/b") -> Repository:
    repository = Repository(
        owner_id=owner.id,
        url=url,
        status=TaskStatus.DONE.value,
    )
    session.add(repository)
    session.flush()
    return repository


def _job(
    session: Session,
    *,
    batch_id: str,
    owner: User | None,
    repository: Repository | None,
    kind: str = "repo",
) -> TrainingJob:
    return training_jobs.enqueue_job(
        session,
        batch_id=batch_id,
        kind=kind,
        owner_id=owner.id if owner else None,
        repository_id=repository.id if repository else None,
        payload={"models": ["logistic"]},
    )


def test_thread_batch_finishes_job(session: Session, monkeypatch) -> None:
    """线程模式训练结束后必须结清 training_job，否则配额被僵尸 PENDING 占满（BUG #102）。"""
    from sqlalchemy.orm import sessionmaker

    from app.models.model_run import ModelRun
    from app.services import training_batches

    owner = _owner(session)
    repository = _repository(session, owner)
    session.add(
        ModelRun(
            name="logistic-thread",
            model_type="logistic",
            feature_set="kamei14",
            repository_id=repository.id,
            batch_id="batch-thread",
            status="PENDING",
        )
    )
    job = _job(session, batch_id="batch-thread", owner=owner, repository=repository)
    session.commit()

    factory = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(training_batches, "SessionLocal", factory)
    monkeypatch.setattr(training_batches, "_execute", lambda *args, **kwargs: None)

    training_batches._run_batch("batch-thread", None, {})

    session.expire_all()
    stored = session.get(TrainingJob, job.id)
    assert stored is not None
    assert stored.status == training_jobs.JOB_SUCCEEDED
    assert stored.finished_at is not None
    assert training_jobs.active_job_counts(session, owner.id) == (0, 0)


def test_enqueue_job_writes_pending_row(session: Session) -> None:
    """入队：状态 PENDING，带上账号与仓库，attempts 从 0 开始。"""
    owner = _owner(session)
    repository = _repository(session, owner)
    _job(session, batch_id="b1", owner=owner, repository=repository)
    session.commit()

    stored = session.scalars(session.query(TrainingJob).filter_by(batch_id="b1").statement).one()
    assert stored.status == training_jobs.JOB_PENDING
    assert stored.owner_id == owner.id
    assert stored.repository_id == repository.id
    assert stored.attempts == 0


def test_claim_job_marks_running_and_leases(session: Session) -> None:
    """领取：改 RUNNING、记执行器、写租约、attempts 加一。"""
    owner = _owner(session, "claim-user")
    repository = _repository(session, owner, "https://github.com/c/d")
    _job(session, batch_id="b2", owner=owner, repository=repository)
    session.commit()

    moment = _now()
    claimed = training_jobs.claim_job(session, executor_id="ex-1", now=moment)

    assert claimed is not None
    assert claimed.batch_id == "b2"
    assert claimed.status == training_jobs.JOB_RUNNING
    assert claimed.executor_id == "ex-1"
    assert claimed.attempts == 1
    assert claimed.lease_until == moment + timedelta(seconds=training_jobs.LEASE_SECONDS)


def test_claim_job_returns_none_when_queue_empty(session: Session) -> None:
    """空队列：返回 None，不报错。"""
    assert training_jobs.claim_job(session, executor_id="ex-2") is None


def test_claim_job_skips_claimed_rows(session: Session) -> None:
    """已被领走的任务不会被第二个人重复领取。"""
    owner = _owner(session, "skip-user")
    repository = _repository(session, owner, "https://github.com/e/f")
    _job(session, batch_id="first", owner=owner, repository=repository)
    _job(session, batch_id="second", owner=owner, repository=repository)
    session.commit()

    first = training_jobs.claim_job(session, executor_id="ex-3")
    second = training_jobs.claim_job(session, executor_id="ex-4")

    assert first is not None and first.batch_id == "first"
    assert second is not None and second.batch_id == "second"
    assert training_jobs.claim_job(session, executor_id="ex-5") is None


def test_finish_job_marks_success(session: Session) -> None:
    """成功收尾：状态 SUCCEEDED、清执行器与租约、写完成时间。"""
    owner = _owner(session, "finish-user")
    repository = _repository(session, owner, "https://github.com/g/h")
    _job(session, batch_id="b3", owner=owner, repository=repository)
    session.commit()
    job = training_jobs.claim_job(session, executor_id="ex-6")

    training_jobs.finish_job(session, job, ok=True)

    assert job.status == training_jobs.JOB_SUCCEEDED
    assert job.executor_id is None
    assert job.lease_until is None
    assert job.finished_at is not None


def test_finish_job_marks_failure_with_error(session: Session) -> None:
    """失败收尾：状态 FAILED 并保留错误信息（截断到 500 字）。"""
    owner = _owner(session, "fail-user")
    repository = _repository(session, owner, "https://github.com/i/j")
    _job(session, batch_id="b4", owner=owner, repository=repository)
    session.commit()
    job = training_jobs.claim_job(session, executor_id="ex-7")

    training_jobs.finish_job(session, job, ok=False, error="x" * 800)

    assert job.status == training_jobs.JOB_FAILED
    assert job.error is not None and len(job.error) == 500


def test_recover_expired_job_requeues(session: Session) -> None:
    """租约过期且还有重试机会：回队列，清执行器。"""
    owner = _owner(session, "recover-user")
    repository = _repository(session, owner, "https://github.com/k/l")
    _job(session, batch_id="b5", owner=owner, repository=repository)
    session.commit()
    job = training_jobs.claim_job(session, executor_id="ex-8", now=_now() - timedelta(minutes=10))

    count = training_jobs.recover_expired_jobs(session, now=_now())

    assert count == 1
    assert session.get(TrainingJob, job.id).status == training_jobs.JOB_PENDING


def test_recover_expired_job_fails_after_max_attempts(session: Session) -> None:
    """重试用尽：判 FAILED 并写完成时间。"""
    owner = _owner(session, "exhaust-user")
    repository = _repository(session, owner, "https://github.com/m/n")
    job = _job(session, batch_id="b6", owner=owner, repository=repository)
    job.status = training_jobs.JOB_RUNNING
    job.attempts = training_jobs.MAX_ATTEMPTS
    job.lease_until = _now() - timedelta(minutes=1)
    session.commit()

    training_jobs.recover_expired_jobs(session, now=_now())

    stored = session.get(TrainingJob, job.id)
    assert stored.status == training_jobs.JOB_FAILED
    assert stored.finished_at is not None


def test_recover_keeps_healthy_running_job(session: Session) -> None:
    """租约未过期的 RUNNING 任务不能被回收。"""
    owner = _owner(session, "healthy-user")
    repository = _repository(session, owner, "https://github.com/o/p")
    job = _job(session, batch_id="b7", owner=owner, repository=repository)
    job.status = training_jobs.JOB_RUNNING
    job.lease_until = _now() + timedelta(minutes=5)
    session.commit()

    assert training_jobs.recover_expired_jobs(session, now=_now()) == 0
    assert session.get(TrainingJob, job.id).status == training_jobs.JOB_RUNNING


def test_concurrency_limit_per_owner(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """同一账号活动任务达到上限时抛 409。"""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "training_max_per_owner", 1, raising=False)
    owner = _owner(session, "limit-user")
    repository = _repository(session, owner, "https://github.com/q/r")
    _job(session, batch_id="b8", owner=owner, repository=repository)
    session.commit()

    with pytest.raises(ApiError) as excinfo:
        training_jobs.check_concurrency(session, owner.id)

    assert excinfo.value.code == ErrorCode.TRAINING_CONCURRENCY_LIMIT


def test_concurrency_limit_global(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """全库活动任务达到上限时，即便新账号也会被拦。"""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "training_max_per_owner", 99, raising=False)
    monkeypatch.setattr(settings, "training_max_concurrent", 1, raising=False)
    owner = _owner(session, "global-limit-user")
    other = _owner(session, "other-user")
    repository = _repository(session, owner, "https://github.com/s/t")
    _job(session, batch_id="b9", owner=owner, repository=repository)
    session.commit()

    with pytest.raises(ApiError) as excinfo:
        training_jobs.check_concurrency(session, other.id)

    assert excinfo.value.code == ErrorCode.TRAINING_CONCURRENCY_LIMIT
