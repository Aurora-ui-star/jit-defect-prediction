"""仓库接入的业务编排（任务 3.1 / 3.2 / 3.4 / 3.8）。

职责：
- 校验仓库地址格式（3.1）与提交数上限范围（3.4）；
- 按 url 查重：已存在则复用记录并重新排队，运行中则拒绝重复投递（3.2）；
- 投递离线分析任务，把状态置为 QUEUED（3.8）。

本层不直接访问数据库方言，只依赖仓储层。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.repository import Repository, TaskStatus
from app.repositories import CommitRepo, RepositoryRepo

#: 公开 Git 仓库地址格式（http/https，可带 .git 后缀，不含空格）。
GIT_URL_PATTERN = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)
GITHUB_HOSTS = frozenset({"github.com", "www.github.com"})


def validate_url(url: str) -> str:
    """校验仓库地址格式（3.1）；非法抛 INVALID_URL。"""
    candidate = (url or "").strip()
    if not GIT_URL_PATTERN.match(candidate) or len(candidate) > 255:
        raise ApiError(ErrorCode.INVALID_URL)
    host = (urlsplit(candidate).hostname or "").lower()
    if host not in GITHUB_HOSTS:
        raise ApiError(
            ErrorCode.INVALID_URL,
            "仓库地址仅支持 GitHub（https://github.com/owner/repo）",
        )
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
    owner_id: int | None = None,
    skip_labeling: bool | None = None,
    feature_sets: list[str] | None = None,
) -> RegistrationResult:
    """接入一个仓库（3.1 / 3.2）：校验 → 查重 → 置 QUEUED → 投递任务。

    - 地址非法 → INVALID_URL
    - 上限越界 → MAX_COMMITS_OUT_OF_RANGE
    - 已存在且正在分析 → REPO_ALREADY_ANALYZING
    - 已存在但非运行中 → 复用记录并重新排队（reused=True）

    `owner_id` 是接入者；两个账号接入同一个地址会各自得到一条记录。
    `skip_labeling`、`feature_sets` 为 None 时：新建仓库取默认值（False / kamei14），
    已有仓库保留原设置。
    """
    checked_url = validate_url(url)
    limit = validate_max_commits(max_commits)

    repo_repo = RepositoryRepo(session)
    existing = repo_repo.get_by_url(checked_url, owner_id)
    if existing is not None:
        if existing.status == TaskStatus.RUNNING.value:
            raise ApiError(ErrorCode.REPO_ALREADY_ANALYZING)
        updated = repo_repo.upsert(
            checked_url,
            owner_id=owner_id,
            max_commits=limit,
            status=TaskStatus.QUEUED.value,
            skip_labeling=skip_labeling,
            feature_sets=feature_sets,
        )
        session.commit()
        session.refresh(updated)
        dispatch_analysis(updated)
        return RegistrationResult(repository=updated, reused=True)

    created = repo_repo.upsert(
        checked_url,
        owner_id=owner_id,
        max_commits=limit,
        status=TaskStatus.QUEUED.value,
        skip_labeling=skip_labeling,
        feature_sets=feature_sets,
    )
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
    owner_id: int | None = None,
) -> tuple[list[Repository], int]:
    """分页查询仓库列表，按 created_at 倒序（API-02）。

    `status` 非空时按任务状态过滤；返回 (当前页记录, 总记录数)。
    """
    settings = get_settings()
    page_size = settings.page_size_default if size is None else min(size, settings.page_size_max)
    page = max(page, 1)

    repo_repo = RepositoryRepo(session)
    offset = (page - 1) * page_size
    items, total = repo_repo.page_recent(
        status=status, offset=offset, limit=page_size, owner_id=owner_id
    )
    return items, total


def commit_count(session: Session, repository_id: int) -> int:
    """返回某仓库已解析的提交数（API-02 进度展示用）。"""
    return CommitRepo(session).count_by_repository(repository_id)


def labeled_commit_count(session: Session, repository_id: int) -> int:
    """返回某仓库已有缺陷引入标记（非空标签）的提交数。"""
    stmt = (
        select(func.count())
        .select_from(Commit)
        .where(
            Commit.repository_id == repository_id,
            Commit.is_defect_introducing.is_not(None),
        )
    )
    return int(session.scalar(stmt) or 0)
