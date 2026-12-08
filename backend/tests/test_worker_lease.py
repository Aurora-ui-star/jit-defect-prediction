"""worker 租约：原子领取、续租、过期回收与重试上限。"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from app.models.repository import Repository, TaskStatus
from app.offline import worker


def _repository(session: Session, url: str, status: str = TaskStatus.QUEUED.value) -> Repository:
    repository = Repository(url=url, max_commits=500, status=status)
    session.add(repository)
    session.commit()
    session.refresh(repository)
    return repository


def test_claim_marks_worker_lease_and_attempts(session: Session) -> None:
    repository = _repository(session, "https://github.com/a/one")
    now = worker._now()

    claimed = worker._claim(session, worker_id="w-1", now=now)

    assert claimed is not None
    assert claimed.id == repository.id
    assert claimed.status == TaskStatus.RUNNING.value
    assert claimed.worker_id == "w-1"
    assert claimed.lease_until is not None
    assert claimed.lease_until > now
    assert claimed.attempts == 1


def test_claim_takes_next_task_once_first_is_taken(session: Session) -> None:
    first = _repository(session, "https://github.com/a/one")
    second = _repository(session, "https://github.com/a/two")

    claimed_first = worker._claim(session, worker_id="w-1")
    claimed_second = worker._claim(session, worker_id="w-2")

    assert claimed_first is not None and claimed_first.id == first.id
    assert claimed_second is not None and claimed_second.id == second.id


def test_claim_returns_none_when_queue_is_empty(session: Session) -> None:
    _repository(session, "https://github.com/a/done", status=TaskStatus.DONE.value)

    assert worker._claim(session, worker_id="w-1") is None


def test_recover_only_takes_expired_leases(session: Session) -> None:
    now = worker._now()
    alive = _repository(session, "https://github.com/a/alive", status=TaskStatus.RUNNING.value)
    alive.worker_id = "w-1"
    alive.lease_until = now + timedelta(minutes=1)
    alive.attempts = 1

    dead = _repository(session, "https://github.com/a/dead", status=TaskStatus.RUNNING.value)
    dead.worker_id = "w-2"
    dead.lease_until = now - timedelta(minutes=1)
    dead.attempts = 1
    session.commit()

    recovered = worker.recover_interrupted_tasks(session, now=now)

    assert recovered == 1
    session.refresh(alive)
    session.refresh(dead)
    assert alive.status == TaskStatus.RUNNING.value
    assert alive.worker_id == "w-1"
    assert dead.status == TaskStatus.QUEUED.value
    assert dead.worker_id is None
    assert dead.lease_until is None


def test_recover_fails_task_after_too_many_attempts(session: Session) -> None:
    now = worker._now()
    repository = _repository(session, "https://github.com/a/three", status=TaskStatus.RUNNING.value)
    repository.lease_until = now - timedelta(minutes=1)
    repository.attempts = worker.MAX_ATTEMPTS
    session.commit()

    worker.recover_interrupted_tasks(session, now=now)

    session.refresh(repository)
    assert repository.status == TaskStatus.FAILED.value


def test_release_clears_lease(session: Session) -> None:
    repository = _repository(session, "https://github.com/a/release")
    claimed = worker._claim(session, worker_id="w-1")
    assert claimed is not None

    worker._release(session, claimed)

    session.refresh(repository)
    assert repository.worker_id is None
    assert repository.lease_until is None
    assert repository.status == TaskStatus.RUNNING.value
