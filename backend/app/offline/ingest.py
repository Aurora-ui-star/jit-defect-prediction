"""仓库接入与提交历史解析的离线编排（3.3 / 3.4 / 3.5 / 3.8）。

口径见本变更 design.md：离线分析层只写数据库，以「仓库 + 提交哈希」为幂等键；
任务状态在 QUEUED -> RUNNING -> DONE / FAILED 之间流转。
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.repository import Repository, TaskStatus
from app.offline.modules import modules_of
from app.offline.repo import CommitInfo, GitRepo
from app.repositories import CommitRepo

#: 克隆进度的回调签名：已处理提交数、总提交数。
ProgressCallback = Callable[[int, int], None]


class CloneError(RuntimeError):
    """仓库克隆失败（地址不可达或非公开）。"""


@dataclass(frozen=True)
class ParseResult:
    """一次提交历史解析的结果统计。"""

    parsed: int
    total_available: int
    truncated: bool


def clone_repository(url: str, dest: str | Path, *, timeout: int = 600) -> Path:
    """完整克隆到目标目录；已存在则直接复用。

    不使用 `--depth` 浅克隆：SZZ 回溯与年龄/经验类特征都需要完整历史。
    仅用于离线分析，失败抛 CloneError，由调用方置任务为 FAILED。
    """
    target = Path(dest)
    if (target / ".git").exists():
        return target
    target.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            ["git", "clone", "--quiet", url, str(target)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=timeout,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise CloneError(f"克隆失败：{url}") from exc
    return target


def parse_and_persist(
    session: Session,
    repository: Repository,
    repo_path: str | Path,
    *,
    max_commits: int | None = None,
    progress: ProgressCallback | None = None,
) -> ParseResult:
    """解析提交历史并按「仓库 + 提交哈希」幂等落库。

    只保留最近 `max_commits` 次提交（按提交时间升序截断尾部），默认取仓库上的上限。
    """
    limit = max_commits if max_commits is not None else repository.max_commits
    git = GitRepo(repo_path)
    timeline = git.timeline()
    total = len(timeline)

    selected = timeline[-limit:] if limit and total > limit else timeline
    commit_repo = CommitRepo(session)
    for index, info in enumerate(selected, start=1):
        commit_repo.upsert(_to_commit(repository.id, info, git))
        if progress is not None:
            progress(index, len(selected))
    session.commit()

    return ParseResult(
        parsed=len(selected),
        total_available=total,
        truncated=len(selected) < total,
    )


def _to_commit(repository_id: int, info: CommitInfo, git: GitRepo) -> Commit:
    """把 GitRepo 的提交信息映射为 Commit 实体（含增删行数与变更文件数）。"""
    added = deleted = 0
    for change in git.changed_files(info.hash):
        added += change.added
        deleted += change.deleted
    return Commit(
        repository_id=repository_id,
        commit_hash=info.hash,
        author=info.author,
        committed_at=info.committed_at.replace(tzinfo=None),
        lines_added=added,
        lines_deleted=deleted,
        files_changed=len(info.files),
        modules=modules_of(info.files),
        changed_lines=git.added_line_ranges(info.hash),
    )


def run_ingestion(
    session: Session,
    repository: Repository,
    repo_path: str | Path,
    *,
    progress: ProgressCallback | None = None,
) -> ParseResult:
    """执行一次完整的接入任务：置 RUNNING -> 解析落库 -> DONE / FAILED。

    成功时一并记录默认分支与最近分析时间——此前这两个字段从未被赋值，
    导致接口返回恒为空、前端无法展示。
    失败时把状态置为 FAILED 并向上抛出，便于调用方记录原因。
    """
    repository.status = TaskStatus.RUNNING.value
    session.flush()
    try:
        result = parse_and_persist(session, repository, repo_path, progress=progress)
    except Exception:
        session.rollback()
        repository.status = TaskStatus.FAILED.value
        session.commit()
        raise
    repository.status = TaskStatus.DONE.value
    # 克隆后即处于默认分支，用它回填 default_branch；读取失败不影响任务成败
    repository.default_branch = GitRepo(repo_path).current_branch() or repository.default_branch
    # 与 commit.committed_at 的存储口径一致：UTC 且去掉时区信息
    repository.last_analyzed_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    return result


def ordered_hashes(commits: Sequence[Commit]) -> list[str]:
    """返回按提交时间升序的提交哈希（测试与调试用）。"""
    return [c.commit_hash for c in sorted(commits, key=lambda c: c.committed_at)]
