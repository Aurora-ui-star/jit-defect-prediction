"""离线分析 worker：轮询 QUEUED 任务并执行解析（3.11 / 3.12 / 3.13）。

口径见 design.md 的 D23 / D24：单进程轮询、按主键先后领取、
克隆目录落在仓库根的 `data/repos/<仓库ID>`，启动时复位残留的 `RUNNING` 任务。
"""

from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.feature_vector import FeatureSet
from app.models.repository import AnalysisStage, Repository, TaskStatus
from app.offline.ingest import CloneError, clone_repository
from app.offline.pipeline import PipelineCancelled, PipelineConfig, run_pipeline
from app.offline.semantic import CodeEncoder
from app.offline.sync import sync_all
from app.repositories import CommitRepo

logger = logging.getLogger(__name__)

#: 默认克隆目录：仓库根的 `data/repos/<仓库ID>`（`.gitignore` 已忽略 `/data/`）。
DEFAULT_WORK_DIR = Path(__file__).resolve().parents[3] / "data" / "repos"
DEFAULT_POLL_SECONDS = 5.0


@dataclass(frozen=True)
class WorkerResult:
    """一次任务执行的结果。"""

    repository_id: int
    status: str
    commits: int

    @property
    def ok(self) -> bool:
        """任务是否成功完成。"""
        return self.status == TaskStatus.DONE.value


def recover_interrupted_tasks(session: Session) -> int:
    """把残留的 `RUNNING` 任务复位为 `QUEUED`（D24：单 worker 部署假设）。

    返回复位条数；没有中断任务时返回 0。
    """
    result = session.execute(
        update(Repository)
        .where(Repository.status == TaskStatus.RUNNING.value)
        .values(status=TaskStatus.QUEUED.value, stage=None)
    )
    session.commit()
    recovered = int(result.rowcount or 0)
    if recovered:
        logger.info("复位 %d 个中断的分析任务", recovered)
    return recovered


def _claim(session: Session) -> Repository | None:
    """领取最早的 QUEUED 任务并置为 RUNNING（D23：单进程，无需加锁）。"""
    stmt = (
        select(Repository)
        .where(Repository.status == TaskStatus.QUEUED.value)
        .order_by(Repository.id)
    )
    repository = session.scalar(stmt)
    if repository is None:
        return None
    repository.status = TaskStatus.RUNNING.value
    session.commit()
    return repository


def _mark_failed(session: Session, repository: Repository) -> None:
    session.rollback()
    repository.status = TaskStatus.FAILED.value
    # 刷心跳：否则前端会看到「失败」但心跳停在几分钟前，误判成"还在跑"
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()


def run_once(
    session: Session,
    *,
    work_dir: Path | str = DEFAULT_WORK_DIR,
    config: PipelineConfig | None = None,
    encoder: CodeEncoder | None = None,
) -> WorkerResult | None:
    """领取并执行一个任务；没有待处理任务时返回 None。"""
    repository = _claim(session)
    if repository is None:
        return None

    target = Path(work_dir) / str(repository.id)
    try:
        # 克隆可能要几十秒，先把阶段写出来——否则这段时间前端只看到「运行中」而无内容，
        # 和「卡死」无法区分。
        repository.status = TaskStatus.RUNNING.value
        repository.stage = AnalysisStage.CLONE.value
        repository.progress_done = 0
        repository.progress_total = None
        repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
        session.commit()

        clone_repository(repository.url, target)
        run_pipeline(session, repository, target, config=config, encoder=encoder)
    except CloneError:
        logger.exception("仓库 %s 克隆失败", repository.id)
        _mark_failed(session, repository)
        return WorkerResult(repository.id, TaskStatus.FAILED.value, 0)
    except PipelineCancelled:
        # 用户取消：保留已入库的数据，不把任务判成失败
        session.rollback()
        commits = CommitRepo(session).count_by_repository(repository.id)
        logger.info("仓库 %s 分析已取消，保留 %d 条提交", repository.id, commits)
        return WorkerResult(repository.id, TaskStatus.CANCELED.value, commits)
    except Exception:  # noqa: BLE001 - worker 不能因单个任务失败而退出
        logger.exception("仓库 %s 分析失败", repository.id)
        _mark_failed(session, repository)
        return WorkerResult(repository.id, TaskStatus.FAILED.value, 0)

    # 与 commit.committed_at 同口径：UTC 且去掉时区信息。
    # 原先用 datetime.now() 存本地时间，在东八区会比提交时间晚 8 小时，
    # 前端把两者并排显示时会出现「同步时间晚于最新提交」的错觉。
    repository.last_analyzed_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    commits = CommitRepo(session).count_by_repository(repository.id)
    logger.info("仓库 %s 分析完成：%d 条提交", repository.id, commits)
    return WorkerResult(repository.id, repository.status, commits)


def run_forever(
    *,
    work_dir: Path | str = DEFAULT_WORK_DIR,
    poll_seconds: float = DEFAULT_POLL_SECONDS,
    config: PipelineConfig | None = None,
    encoder: CodeEncoder | None = None,
    sync_enabled: bool = False,
    sync_interval_seconds: float = 1800.0,
) -> None:
    """持续轮询并执行任务；空闲时休眠。

    `sync_enabled` 打开后，每 `sync_interval_seconds` 巡检一次已分析仓库（A7），
    发现新提交就把仓库重新排队，由主循环执行增量分析。
    """
    logger.info(
        "离线 worker 启动：work_dir=%s，轮询间隔=%.1fs，定时同步=%s（间隔 %.0fs）",
        work_dir,
        poll_seconds,
        "开" if sync_enabled else "关",
        sync_interval_seconds,
    )
    last_sync = time.monotonic()
    while True:
        if sync_enabled and time.monotonic() - last_sync >= sync_interval_seconds:
            try:
                with SessionLocal() as session:
                    summary = sync_all(session, work_dir=work_dir)
                logger.info("定时同步完成：%s", summary)
            except Exception:  # noqa: BLE001 - 巡检失败不应让 worker 退出
                logger.exception("定时同步异常")
            last_sync = time.monotonic()

        try:
            with SessionLocal() as session:
                result = run_once(session, work_dir=work_dir, config=config, encoder=encoder)
        except Exception:  # noqa: BLE001 - 保持进程存活
            logger.exception("worker 轮询异常")
            result = None
        if result is None:
            time.sleep(poll_seconds)
        else:
            logger.info("任务结果：%s", result)


def _build_encoder() -> CodeEncoder:
    """构造真实的语义编码器（默认 CodeBERT）；模型未下载时抛错。"""
    from app.offline.semantic import TransformersCodeEncoder

    return TransformersCodeEncoder()


def main(argv: Sequence[str] | None = None) -> int:
    """命令行入口：`python -m app.offline.worker [--once] [--no-semantic]`。

    语义特征**默认尝试启用**：模型已下载时走 `kamei14+semantic`，未下载（或未装
    transformers/torch）时自动回退为 `kamei14` 并给出提示，不中断分析。
    """
    parser = argparse.ArgumentParser(description="离线分析 worker（轮询 QUEUED 任务）")
    parser.add_argument("--once", action="store_true", help="只执行一个任务后退出")
    parser.add_argument("--work-dir", default=str(DEFAULT_WORK_DIR), help="克隆根目录")
    parser.add_argument("--poll", type=float, default=DEFAULT_POLL_SECONDS, help="轮询间隔（秒）")
    parser.add_argument(
        "--no-semantic",
        action="store_true",
        help="只用 Kamei 14 维特征，不加载深层语义模型（默认会尝试加载）",
    )
    parser.add_argument(
        "--train", action="store_true", help="执行模型训练阶段（结果写入 model_run）"
    )
    parser.add_argument(
        "--predict", action="store_true", help="执行预测阶段（写入 prediction，需已有生效模型）"
    )
    parser.add_argument(
        "--min-samples", type=int, default=None, help="训练所需最小样本数（默认 10）"
    )
    parser.add_argument(
        "--train-only",
        action="store_true",
        help="只训练与预测，跳过解析/标注/特征计算（复用已入库的特征，调模型时用）",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="开启定时同步：定期巡检已分析仓库并拉取新提交（A7）",
    )
    parser.add_argument(
        "--sync-interval",
        type=float,
        default=None,
        help="定时同步间隔（秒），默认读 JIT_SYNC_INTERVAL_SECONDS（1800）",
    )
    args = parser.parse_args(argv)
    settings = get_settings()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    encoder: CodeEncoder | None = None
    if not args.no_semantic:
        try:
            encoder = _build_encoder()
        except Exception as exc:  # noqa: BLE001 - 模型未下载属于正常降级，不中断分析
            logger.warning("语义模型不可用（%s），本次只用 Kamei 14 维特征", exc)

    config = PipelineConfig(
        semantic=encoder is not None,
        training=args.train,
        prediction=args.predict,
        feature_set=(
            FeatureSet.KAMEI14_SEMANTIC.value if encoder is not None else FeatureSet.KAMEI14.value
        ),
    )
    if args.min_samples is not None:
        config.min_samples = args.min_samples
    config.train_only = args.train_only

    with SessionLocal() as session:
        recover_interrupted_tasks(session)

    if not args.once:
        run_forever(
            work_dir=args.work_dir,
            poll_seconds=args.poll,
            config=config,
            encoder=encoder,
            sync_enabled=args.sync or settings.sync_enabled,
            sync_interval_seconds=(
                args.sync_interval
                if args.sync_interval is not None
                else float(settings.sync_interval_seconds)
            ),
        )
        return 0

    with SessionLocal() as session:
        result = run_once(session, work_dir=args.work_dir, config=config, encoder=encoder)
    if result is None:
        logger.info("没有待处理任务")
        return 1
    print(f"repository={result.repository_id} status={result.status} commits={result.commits}")
    return 0 if result.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
