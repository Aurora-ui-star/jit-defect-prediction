"""离线分析 worker 测试（任务 3.11 / 3.12）。

覆盖：无待处理任务、解析成功置 DONE、克隆失败置 FAILED、跳过非 QUEUED 任务。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.repository import TaskStatus
from app.offline.worker import recover_interrupted_tasks, run_once
from app.repositories import CommitRepo, RepositoryRepo

T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-02T10:00:00+00:00"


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
        "GIT_AUTHOR_NAME": "Alice",
        "GIT_AUTHOR_EMAIL": "alice@example.com",
        "GIT_COMMITTER_NAME": "Alice",
        "GIT_COMMITTER_EMAIL": "alice@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def source_repo(tmp_path: Path) -> Path:
    """本地样例仓库，充当 worker 的「远端」（git clone 本地路径即可）。"""
    path = tmp_path / "source"
    path.mkdir()
    _git(path, "init", "-q")

    (path / "a.py").write_text("l1\nl2\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "初始提交", T1)

    (path / "a.py").write_text("l1\nl2\nl3\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "第二次提交", T2)
    return path


def test_run_once_returns_none_without_queued_task(session: Session, tmp_path: Path) -> None:
    assert run_once(session, work_dir=tmp_path / "work") is None


def test_run_once_parses_and_marks_done(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    repository = RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()

    result = run_once(session, work_dir=tmp_path / "work")

    assert result is not None
    assert result.repository_id == repository.id
    assert result.status == TaskStatus.DONE.value
    assert result.ok is True
    assert result.commits == 2

    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value
    assert repository.last_analyzed_at is not None
    assert CommitRepo(session).count_by_repository(repository.id) == 2
    # 克隆目录按 D23 落在 work_dir/<仓库ID>
    assert (tmp_path / "work" / str(repository.id) / ".git").exists()


def test_run_once_is_idempotent_on_rerun(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    repository = RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()
    run_once(session, work_dir=tmp_path / "work")
    commits = CommitRepo(session).count_by_repository(repository.id)

    # 再次排队并执行：复用克隆目录，提交行数不变
    RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()
    result = run_once(session, work_dir=tmp_path / "work")

    assert result is not None
    assert result.status == TaskStatus.DONE.value
    assert CommitRepo(session).count_by_repository(repository.id) == commits == 2


def test_run_once_marks_failed_on_clone_error(session: Session, tmp_path: Path) -> None:
    repository = RepositoryRepo(session).upsert(str(tmp_path / "does-not-exist"), max_commits=200)
    session.commit()

    result = run_once(session, work_dir=tmp_path / "work")

    assert result is not None
    assert result.status == TaskStatus.FAILED.value
    assert result.ok is False

    session.refresh(repository)
    assert repository.status == TaskStatus.FAILED.value
    assert CommitRepo(session).count_by_repository(repository.id) == 0


def test_run_once_ignores_non_queued_repositories(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    RepositoryRepo(session).upsert(
        str(source_repo), max_commits=200, status=TaskStatus.RUNNING.value
    )
    session.commit()

    assert run_once(session, work_dir=tmp_path / "work") is None


def test_recover_resets_running_tasks(session: Session, source_repo: Path) -> None:
    repository = RepositoryRepo(session).upsert(
        str(source_repo), max_commits=200, status=TaskStatus.RUNNING.value
    )
    session.commit()

    assert recover_interrupted_tasks(session) == 1

    session.refresh(repository)
    assert repository.status == TaskStatus.QUEUED.value


def test_recover_is_noop_without_running_tasks(session: Session) -> None:
    assert recover_interrupted_tasks(session) == 0


def test_recovered_task_is_executed_and_stays_idempotent(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    repository = RepositoryRepo(session).upsert(
        str(source_repo), max_commits=200, status=TaskStatus.RUNNING.value
    )
    session.commit()

    recover_interrupted_tasks(session)
    result = run_once(session, work_dir=tmp_path / "work")

    assert result is not None
    assert result.status == TaskStatus.DONE.value
    assert result.commits == 2

    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value
    # 复位后重新执行，幂等键保证不产生重复提交
    assert CommitRepo(session).count_by_repository(repository.id) == 2


def test_recover_resets_multiple_stuck_tasks(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    first = RepositoryRepo(session).upsert(
        str(source_repo), max_commits=200, status=TaskStatus.RUNNING.value
    )
    other = RepositoryRepo(session).upsert(
        str(tmp_path / "other"), max_commits=200, status=TaskStatus.RUNNING.value
    )
    session.commit()

    assert recover_interrupted_tasks(session) == 2

    session.refresh(first)
    session.refresh(other)
    assert first.status == TaskStatus.QUEUED.value
    assert other.status == TaskStatus.QUEUED.value
