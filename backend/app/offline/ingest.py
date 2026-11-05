"""仓库接入与提交历史解析的离线编排（3.3 / 3.4 / 3.5 / 3.8）。

口径见本变更 design.md：离线分析层只写数据库，以「仓库 + 提交哈希」为幂等键；
任务状态在 QUEUED -> RUNNING -> DONE / FAILED 之间流转。

## 进度为什么要边解析边落盘

worker 是独立进程，前端只能通过 API 读库。原实现把 2000 次提交的 upsert 攒到
循环结束后一次性 `commit()`，解析途中另一个连接看不到任何新数据，前端只能显示
「排队中 / 已完成」——**无法区分「在跑」与「卡死」**。

现在按「每 N 条 或 距上次落盘 ≥ 1 秒」双条件节流落盘：既让前端拿到真实进度，
又不至于每条提交都 fsync 把整体拖慢。中途落盘是安全的——`upsert` 以
「仓库 + 提交哈希」为幂等键，失败重跑不会产生重复行。
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commit import Commit
from app.models.repository import AnalysisStage, Repository, TaskStatus
from app.offline.modules import modules_of
from app.offline.repo import CommitInfo, GitRepo
from app.repositories import CommitRepo

logger = logging.getLogger(__name__)

#: 克隆进度的回调签名：已处理提交数、总提交数。
ProgressCallback = Callable[[int, int], None]

#: 每处理这么多条提交就落盘一次进度（与时间节流取先到者）。
PROGRESS_EVERY_COMMITS = 100

#: 距上次落盘超过这么多秒也落盘一次。
#: 按时间兜底是为了让小仓库（< PROGRESS_EVERY_COMMITS 条）也能刷新进度，
#: 也让慢速解析时前端看到的心跳不至于太稀疏。
PROGRESS_EVERY_SECONDS = 1.0


class CloneError(RuntimeError):
    """仓库克隆失败（地址不可达或非公开）。"""


@dataclass(frozen=True)
class ParseResult:
    """一次提交历史解析的结果统计。"""

    parsed: int
    total_available: int
    truncated: bool


def resolve_clone_url(url: str, mirror_prefix: str | None = None) -> str:
    """把仓库地址改写为实际用于克隆的地址。

    未配置镜像（或前缀为空）时原样返回。配置后把完整 URL 拼在前缀之后，
    例如 `https://ghfast.top/` + `https://github.com/a/b.git`。

    只改写 http/https 地址：其它形式（`git@host:path`、本地路径）拼镜像没有意义，
    原样返回更安全。前缀末尾有无 `/` 都能正确处理，避免拼出 `//https://`。
    """
    prefix = mirror_prefix if mirror_prefix is not None else get_settings().git_mirror_prefix
    prefix = (prefix or "").strip()
    if not prefix:
        return url
    if not url.lower().startswith(("http://", "https://")):
        return url
    return f"{prefix.rstrip('/')}/{url}"


def _git_proxy_args() -> list[str]:
    """从环境变量读取 HTTP(S) 代理，转成 git 的 -c 参数。

    国内直连 GitHub 经常超时或中断，设置 HTTPS_PROXY 后 clone/pull 会自动走代理；
    没设置时返回空列表，行为与之前一致。
    """
    proxy = (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("HTTP_PROXY")
        or os.environ.get("http_proxy")
    )
    if not proxy:
        return []
    return ["-c", f"http.proxy={proxy}", "-c", f"https.proxy={proxy}"]


def _run_git(args: list[str], *, timeout: int) -> None:
    subprocess.run(
        ["git", *_git_proxy_args(), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=timeout,
    )


def clone_repository(url: str, dest: str | Path, *, timeout: int = 600) -> Path:
    """完整克隆到目标目录；已存在则拉取增量。

    不使用 `--depth` 浅克隆：SZZ 回溯与年龄/经验类特征都需要完整历史。

    健壮性处理：
    - 已存在克隆时先 `git pull`，失败不中断（用本地快照继续，离线也能重跑）；
    - 克隆失败会**清理半成品目录并重试一次**，避免残留的 .git 让下次直接复用坏目录；
    - 设置了 `HTTPS_PROXY` 时自动走代理。
    """
    target = Path(dest)
    if (target / ".git").exists():
        try:
            _run_git(["-C", str(target), "pull", "--ff-only", "--quiet"], timeout=120)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            logger.warning("拉取 %s 失败，改用本地快照继续分析", url)
        return target

    target.mkdir(parents=True, exist_ok=True)
    clone_url = resolve_clone_url(url)
    if clone_url != url:
        logger.info("经镜像克隆：%s → %s", url, clone_url)
    last_error: Exception | None = None
    for attempt in range(1, 3):
        try:
            _run_git(["clone", "--quiet", clone_url, str(target)], timeout=timeout)
            return target
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            last_error = exc
            logger.warning("克隆 %s 第 %d 次失败，清理残留后重试", url, attempt)
            shutil.rmtree(target, ignore_errors=True)
            target.mkdir(parents=True, exist_ok=True)
    raise CloneError(f"克隆失败：{url}") from last_error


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

    解析过程中按 `PROGRESS_EVERY_COMMITS` / `PROGRESS_EVERY_SECONDS` 节流把
    `progress_done` 写回库并提交，使另一个连接（API 进程）能读到真实进度。
    """
    limit = max_commits if max_commits is not None else repository.max_commits
    git = GitRepo(repo_path)
    timeline = git.timeline()
    total = len(timeline)

    selected = timeline[-limit:] if limit and total > limit else timeline
    selected_count = len(selected)

    # 先把分母写进去：前端在解析刚开始时就能显示 0/N，而不是空白重新等
    repository.stage = AnalysisStage.PARSE.value
    repository.progress_done = 0
    repository.progress_total = selected_count
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()

    commit_repo = CommitRepo(session)
    last_flush = time.monotonic()
    for index, info in enumerate(selected, start=1):
        commit_repo.upsert(_to_commit(repository.id, info, git))
        if progress is not None:
            progress(index, selected_count)

        elapsed = time.monotonic() - last_flush
        if index % PROGRESS_EVERY_COMMITS == 0 or elapsed >= PROGRESS_EVERY_SECONDS:
            # 中途落盘：upsert 幂等，重复提交既有行不会产生重复数据。
            # 每次都要重新赋值——commit 之后不依赖之前的脏状态。
            repository.progress_done = index
            repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
            session.commit()
            last_flush = time.monotonic()

    repository.progress_done = selected_count
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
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
    changed_lines, file_diffs = git.diff_snapshot(info.hash)
    return Commit(
        repository_id=repository_id,
        commit_hash=info.hash,
        author=info.author,
        committed_at=info.committed_at.replace(tzinfo=None),
        lines_added=added,
        lines_deleted=deleted,
        files_changed=len(info.files),
        modules=modules_of(info.files),
        changed_lines=changed_lines,
        file_diffs=file_diffs,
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
    # 一开始就宣告阶段：克隆由 worker 完成，这里已进入解析。
    # 若由 worker 直接调用（不经克隆），这个值就是用户看到的第一个阶段。
    repository.stage = AnalysisStage.CLONE.value
    repository.progress_done = 0
    repository.progress_total = None
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    try:
        result = parse_and_persist(session, repository, repo_path, progress=progress)
    except Exception:
        session.rollback()
        repository.status = TaskStatus.FAILED.value
        # 失败时保留 stage 的最后一个值，前端可据此说明"卡在解析的哪一步"；
        # 但要把心跳刷新，避免前端把失败态误算成"还在跑"。
        repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
        session.commit()
        raise
    repository.status = TaskStatus.DONE.value
    # 终态清空 stage：此时进度已不再演进，残留 CLONE/PARSE 会让前端以为还在跑
    repository.stage = None
    # 克隆后即处于默认分支，用它回填 default_branch；读取失败不影响任务成败
    repository.default_branch = GitRepo(repo_path).current_branch() or repository.default_branch
    # 与 commit.committed_at 的存储口径一致：UTC 且去掉时区信息
    repository.last_analyzed_at = datetime.now(UTC).replace(tzinfo=None)
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()
    return result


def ordered_hashes(commits: Sequence[Commit]) -> list[str]:
    """返回按提交时间升序的提交哈希（测试与调试用）。"""
    return [c.commit_hash for c in sorted(commits, key=lambda c: c.committed_at)]
