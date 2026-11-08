"""A7 定时同步：巡检仓库、发现新提交后重新排队。"""

from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.repository import Repository, TaskStatus
from app.offline.sync import sync_all
from app.repositories import RepositoryRepo


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()


@pytest.fixture()
def origin_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "origin"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "tester")
    (repo / "a.txt").write_text("v1", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init")
    return repo


def _commit(repo: Path, text: str) -> None:
    (repo / "a.txt").write_text(text, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", text)


def _repository(
    session: Session, origin: Path, *, status: str = TaskStatus.DONE.value
) -> Repository:
    repository = RepositoryRepo(session).upsert(str(origin))
    repository.status = status
    session.commit()
    return repository


def test_sync_requeues_when_new_commit_arrives(
    session: Session, origin_repo: Path, tmp_path: Path
) -> None:
    repository = _repository(session, origin_repo)
    head = _git(origin_repo, "rev-parse", "HEAD")
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash=head,
            author="tester",
            committed_at=datetime(2026, 1, 1),
        )
    )
    session.commit()
    work_dir = tmp_path / "work"

    first = sync_all(session, work_dir=work_dir)
    assert first == {"up-to-date": 1, "requeued": 0, "failed": 0}

    _commit(origin_repo, "v2")
    second = sync_all(session, work_dir=work_dir)

    assert second["requeued"] == 1
    session.refresh(repository)
    assert repository.status == TaskStatus.QUEUED.value
    assert repository.progress_done == 0


def test_sync_skips_non_done_repository(
    session: Session, origin_repo: Path, tmp_path: Path
) -> None:
    _repository(session, origin_repo, status=TaskStatus.RUNNING.value)

    summary = sync_all(session, work_dir=tmp_path / "work")

    assert summary == {"up-to-date": 0, "requeued": 0, "failed": 0}


def test_sync_requeues_when_no_commits_stored(
    session: Session, origin_repo: Path, tmp_path: Path
) -> None:
    repository = _repository(session, origin_repo)

    summary = sync_all(session, work_dir=tmp_path / "work")

    assert summary["requeued"] == 1
    session.refresh(repository)
    assert repository.status == TaskStatus.QUEUED.value
