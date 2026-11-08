"""A7 定时同步：巡检已分析仓库，拉取新提交后重新排队分析。

最小形态（图 3⑨）：worker 每隔 N 分钟对所有 `DONE` 仓库执行一次
`git pull`，若远端 HEAD 与最近入库的提交不同，就把仓库状态改回 `QUEUED`，
由现有管线做增量分析；没有新提交则不动，避免重复分析。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository, TaskStatus
from app.offline.ingest import CloneError, clone_repository
from app.offline.repo import GitRepo
from app.repositories import CommitRepo

logger = logging.getLogger(__name__)

DEFAULT_WORK_DIR = Path(__file__).resolve().parents[3] / "data" / "repos"


def sync_candidates(session: Session) -> list[Repository]:
    """返回需要巡检的仓库：仅 `DONE`，排队中/运行中/失败的不动。"""
    stmt = (
        select(Repository).where(Repository.status == TaskStatus.DONE.value).order_by(Repository.id)
    )
    return list(session.scalars(stmt))


def sync_repository(
    session: Session,
    repository: Repository,
    *,
    work_dir: Path | str = DEFAULT_WORK_DIR,
) -> str:
    """对单个仓库执行拉取与「是否有新提交」判断，返回处理结果。

    返回值：`up-to-date` / `requeued` / `failed`。
    """
    target = Path(work_dir) / str(repository.id)
    try:
        clone_repository(repository.url, target)
    except CloneError:
        logger.warning("定时同步：仓库 %s 拉取失败", repository.id)
        return "failed"

    try:
        head = GitRepo(target).head()
    except Exception:  # noqa: BLE001 - 单个仓库异常不影响其他仓库
        logger.warning("定时同步：仓库 %s 读取 HEAD 失败", repository.id, exc_info=True)
        return "failed"

    stored = CommitRepo(session).list_by_repository(repository.id)
    latest = stored[-1].commit_hash if stored else None
    if latest == head:
        return "up-to-date"

    repository.status = TaskStatus.QUEUED.value
    repository.stage = None
    repository.progress_done = 0
    repository.progress_total = None
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    logger.info("定时同步：仓库 %s 发现新提交 %s，已重新排队", repository.id, head[:8])
    return "requeued"


def sync_all(session: Session, *, work_dir: Path | str = DEFAULT_WORK_DIR) -> dict[str, int]:
    """巡检全部候选仓库，返回各结果的计数。"""
    summary = {"up-to-date": 0, "requeued": 0, "failed": 0}
    for repository in sync_candidates(session):
        try:
            outcome = sync_repository(session, repository, work_dir=work_dir)
        except Exception:  # noqa: BLE001 - 巡检循环不能因单仓库异常中断
            logger.exception("定时同步：仓库 %s 异常", repository.id)
            outcome = "failed"
        summary[outcome] += 1
    return summary
