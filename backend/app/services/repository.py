"""仓库接入的业务编排（任务 3.1 / 3.2 / 3.4 / 3.8）。

职责：
- 校验仓库地址格式（3.1）与提交数上限范围（3.4）；
- 按 url 查重：已存在则复用记录并重新排队，运行中则拒绝重复投递（3.2）；
- 投递离线分析任务，把状态置为 QUEUED（3.8）；
- 移除仓库及其派生数据（7.16 / 7.17）。

本层不直接访问数据库方言，只依赖仓储层。
"""

from __future__ import annotations

import logging
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.models.repository import Repository, TaskStatus
from app.repositories import CommitRepo, RepositoryRepo

logger = logging.getLogger(__name__)

#: 公开 Git 仓库地址格式（http/https，可带 .git 后缀，不含空格）。
GIT_URL_PATTERN = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)


def validate_url(url: str) -> str:
    """校验仓库地址格式（3.1）；非法抛 INVALID_URL。"""
    candidate = (url or "").strip()
    if not GIT_URL_PATTERN.match(candidate) or len(candidate) > 255:
        raise ApiError(ErrorCode.INVALID_URL)
    return candidate


def validate_max_commits(value: int | None) -> int:
    """校验提交数上限范围（3.4）；越界抛 MAX_COMMITS_OUT_OF_RANGE。"""
    settings = get_settings()
    limit = settings.default_max_commits if value is None else value
    if limit < settings.min_max_commits or limit > settings.max_max_commits:
        raise ApiError(ErrorCode.MAX_COMMITS_OUT_OF_RANGE)
    return limit


@dataclass(frozen=True)
class RegistrationResult:
    """一次仓库接入的结果。"""

    repository: Repository
    reused: bool


def register_repository(
    session: Session,
    url: str,
    *,
    max_commits: int | None = None,
) -> RegistrationResult:
    """接入一个仓库（3.1 / 3.2）：校验 → 查重 → 置 QUEUED → 投递任务。

    - 地址非法 → INVALID_URL
    - 上限越界 → MAX_COMMITS_OUT_OF_RANGE
    - 已存在且正在分析 → REPO_ALREADY_ANALYZING
    - 已存在但非运行中 → 复用记录并重新排队（reused=True）
    """
    checked_url = validate_url(url)
    limit = validate_max_commits(max_commits)

    repo_repo = RepositoryRepo(session)
    existing = repo_repo.get_by_url(checked_url)
    if existing is not None:
        if existing.status == TaskStatus.RUNNING.value:
            raise ApiError(ErrorCode.REPO_ALREADY_ANALYZING)
        updated = repo_repo.upsert(checked_url, max_commits=limit, status=TaskStatus.QUEUED.value)
        session.commit()
        session.refresh(updated)
        dispatch_analysis(updated)
        return RegistrationResult(repository=updated, reused=True)

    created = repo_repo.upsert(checked_url, max_commits=limit, status=TaskStatus.QUEUED.value)
    session.commit()
    session.refresh(created)
    dispatch_analysis(created)
    return RegistrationResult(repository=created, reused=False)


def dispatch_analysis(repository: Repository) -> None:
    """投递离线分析任务（3.8）。

    本版用「数据库任务状态 + 独立进程轮询」替代消息队列（见 design D1）：
    这里只负责保证状态处于 QUEUED，真实的克隆与解析由离线 worker 拾取执行。
    """
    repository.status = TaskStatus.QUEUED.value


def list_repositories(
    session: Session,
    *,
    page: int = 1,
    size: int | None = None,
    status: str | None = None,
) -> tuple[list[Repository], int]:
    """分页查询仓库列表，按 created_at 倒序（API-02）。

    `status` 非空时按任务状态过滤；返回 (当前页记录, 总记录数)。
    """
    settings = get_settings()
    page_size = settings.page_size_default if size is None else min(size, settings.page_size_max)
    page = max(page, 1)

    repo_repo = RepositoryRepo(session)
    offset = (page - 1) * page_size
    items, total = repo_repo.page_recent(status=status, offset=offset, limit=page_size)
    return items, total


def commit_count(session: Session, repository_id: int) -> int:
    """返回某仓库已解析的提交数（API-02 进度展示用）。"""
    return CommitRepo(session).count_by_repository(repository_id)


@dataclass(frozen=True)
class RemovalResult:
    """一次仓库移除的结果统计。"""

    repository_id: int
    url: str
    commits: int
    feature_vectors: int
    predictions: int
    work_dir_removed: bool


def remove_repository(
    session: Session,
    repository_id: int,
    *,
    work_dir: str | Path | None = None,
) -> RemovalResult:
    """移除仓库及其全部派生数据（7.16 / 7.17）。

    - 仓库不存在 → REPOSITORY_NOT_FOUND
    - 正在分析中 → REPO_ALREADY_ANALYZING（worker 此刻正在写这张表，
      删掉会让它写向已消失的行，任务也会因为拿不到仓库而抛错）
    - 其余状态（QUEUED / DONE / FAILED）均可删除

    返回值在删除前先取出（url 等），因为删除后实体已不可访问。
    """
    repo_repo = RepositoryRepo(session)
    repository = repo_repo.get(repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    if repository.status == TaskStatus.RUNNING.value:
        raise ApiError(
            ErrorCode.REPO_ALREADY_ANALYZING,
            "仓库正在分析中，请等待本次分析结束或失败后再移除",
        )

    url = repository.url
    counts = repo_repo.delete_with_children(repository)
    session.commit()

    # 数据库已删干净才清磁盘：反过来的话，磁盘删了但事务回滚，就变成
    # 「有记录、没代码副本」的僵尸仓库，重新分析还得再克隆一次。
    work_dir_removed = _remove_work_dir(repository_id, work_dir)

    return RemovalResult(
        repository_id=repository_id,
        url=url,
        work_dir_removed=work_dir_removed,
        **counts,
    )


def _remove_work_dir(repository_id: int, work_dir: str | Path | None) -> bool:
    """删除该仓库的本地克隆目录；不存在或清理失败都返回 False。

    清理失败**不影响**接口结果：数据库记录已经删掉，残留目录只是占磁盘，
    报错反而会让用户以为删除没成功。所以只记 warning，并把路径写进日志供手工清理。

    默认根目录从 worker 延迟导入：克隆目录由 worker 定义，这里必须是同一个来源。
    在 service 里写第二份路径迟早会漂移，删错目录比不删更糟。
    """
    if work_dir is None:
        from app.offline.worker import DEFAULT_WORK_DIR

        work_dir = DEFAULT_WORK_DIR

    target = Path(work_dir) / str(repository_id)
    if not target.exists():
        return False
    try:
        shutil.rmtree(target)
    except OSError:
        logger.warning("克隆目录清理失败，可手工删除：%s", target, exc_info=True)
        return False
    return True
