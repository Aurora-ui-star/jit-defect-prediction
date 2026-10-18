"""离线解析编排测试（任务 3.3 / 3.4 / 3.5 / 3.8）。

用真实临时 git 仓库验证：提交数解析、上限截断、幂等写入与状态流转。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.repository import TaskStatus
from app.offline import (
    CloneError,
    GitRepo,
    parse_and_persist,
    run_ingestion,
)
from app.repositories import CommitRepo, RepositoryRepo

T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-02T10:00:00+00:00"
T3 = "2026-01-03T10:00:00+00:00"
URL = "https://github.com/example/sample"


def _git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _commit(path: Path, message: str, when: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": "测试",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "测试",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def git_repo(tmp_path: Path) -> Path:
    """三次提交的样例仓库。"""
    path = tmp_path / "sample"
    path.mkdir()
    _git(path, "init", "-q")
    for index, when in enumerate((T1, T2, T3), start=1):
        (path / "a.py").write_text(
            "\n".join(f"l{i}" for i in range(index + 1)) + "\n", encoding="utf-8"
        )
        _git(path, "add", "-A")
        _commit(path, f"提交 {index}", when)
    return path


def _seed_repository(session: Session, *, max_commits: int = 2000):
    repo = RepositoryRepo(session).upsert(URL, max_commits=max_commits)
    session.commit()
    return repo


def _timeline(git_repo: Path):
    """按提交时间升序返回样例仓库的提交信息。"""
    return GitRepo(git_repo).timeline()


def test_parse_and_persist_saves_all_commits(session: Session, git_repo: Path) -> None:
    repository = _seed_repository(session)

    result = parse_and_persist(session, repository, git_repo)

    assert result.parsed == 3
    assert result.total_available == 3
    assert result.truncated is False
    assert CommitRepo(session).count_by_repository(repository.id) == 3

    commits = CommitRepo(session).list_by_repository(repository.id)
    assert commits[0].files_changed == 1
    # 每次提交覆盖写入 a.py：首次 2 行，其后每次 +1 行
    assert [c.lines_added for c in commits] == [2, 1, 1]
    assert all(c.lines_deleted == 0 for c in commits)
    assert all(c.committed_at.tzinfo is None for c in commits)


def test_parse_and_persist_truncates_to_max_commits(session: Session, git_repo: Path) -> None:
    repository = _seed_repository(session)
    all_hashes = [info.hash for info in _timeline(git_repo)]

    result = parse_and_persist(session, repository, git_repo, max_commits=2)

    assert result.parsed == 2
    assert result.total_available == 3
    assert result.truncated is True
    kept = {c.commit_hash for c in CommitRepo(session).list_by_repository(repository.id)}
    assert kept == set(all_hashes[-2:])  # 保留最近两次提交
    assert all_hashes[0] not in kept


def test_parse_and_persist_is_idempotent(session: Session, git_repo: Path) -> None:
    repository = _seed_repository(session)

    parse_and_persist(session, repository, git_repo)
    parse_and_persist(session, repository, git_repo)

    assert CommitRepo(session).count_by_repository(repository.id) == 3


def test_parse_and_persist_reports_progress(session: Session, git_repo: Path) -> None:
    repository = _seed_repository(session)
    seen: list[tuple[int, int]] = []

    parse_and_persist(session, repository, git_repo, progress=lambda d, t: seen.append((d, t)))

    assert seen == [(1, 3), (2, 3), (3, 3)]


def test_run_ingestion_transitions_to_done(session: Session, git_repo: Path) -> None:
    repository = _seed_repository(session)

    run_ingestion(session, repository, git_repo)

    assert repository.status == TaskStatus.DONE.value
    assert CommitRepo(session).count_by_repository(repository.id) == 3


def test_run_ingestion_records_branch_and_analyzed_at(
    session: Session, git_repo: Path
) -> None:
    """解析完成要回填默认分支与最近分析时间（此前两者恒为空）。"""
    repository = _seed_repository(session)
    assert repository.default_branch is None
    assert repository.last_analyzed_at is None

    run_ingestion(session, repository, git_repo)

    assert repository.default_branch
    assert repository.last_analyzed_at is not None
    # 与 commit.committed_at 同口径：UTC 且无时区信息
    assert repository.last_analyzed_at.tzinfo is None


def test_run_ingestion_marks_failed_on_error(session: Session, git_repo: Path) -> None:
    repository = _seed_repository(session)

    with pytest.raises(subprocess.CalledProcessError):
        run_ingestion(session, repository, git_repo / "does-not-exist")

    assert repository.status == TaskStatus.FAILED.value
    # 失败不应留下「已同步时间」
    assert repository.last_analyzed_at is None


def test_clone_error_is_raised(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.offline import ingest

    def _boom(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "git")

    monkeypatch.setattr(ingest.subprocess, "run", _boom)

    with pytest.raises(CloneError):
        ingest.clone_repository(URL, tmp_path / "clone")
