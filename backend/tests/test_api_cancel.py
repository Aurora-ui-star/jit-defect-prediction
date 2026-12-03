"""取消分析任务接口与 worker 领取逻辑测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.repository import Repository
from app.offline import worker


def _seed_repository(session: Session, *, status: str) -> Repository:
    repository = Repository(url="https://github.com/demo/cancel-me", status=status)
    session.add(repository)
    session.flush()
    for index in range(2):
        session.add(
            Commit(
                repository_id=repository.id,
                commit_hash=f"{index + 9000:040x}",
                author="alice",
                committed_at=datetime(2026, 2, 1 + index),
            )
        )
    session.commit()
    return repository


def test_cancel_running_repository_keeps_commits(client, session: Session) -> None:
    repository = _seed_repository(session, status="RUNNING")

    response = client.post(f"/api/v1/repositories/{repository.id}/cancel")

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["repository_id"] == repository.id
    assert data["status"] == "CANCELED"
    assert data["kept_commits"] == 2

    session.expire_all()
    assert session.get(Repository, repository.id).status == "CANCELED"
    # 已取消的任务不会被 worker 再次领取
    assert worker._claim(session) is None


def test_cancel_is_idempotent(client, session: Session) -> None:
    repository = _seed_repository(session, status="QUEUED")

    first = client.post(f"/api/v1/repositories/{repository.id}/cancel").json()["data"]
    second = client.post(f"/api/v1/repositories/{repository.id}/cancel").json()["data"]

    assert first["status"] == "CANCELED"
    assert second["status"] == "CANCELED"
    assert second["kept_commits"] == 2


def test_cancel_finished_repository_keeps_status(client, session: Session) -> None:
    repository = _seed_repository(session, status="DONE")

    data = client.post(f"/api/v1/repositories/{repository.id}/cancel").json()["data"]

    assert data["status"] == "DONE"
    assert data["kept_commits"] == 2


def test_cancel_unknown_repository(client) -> None:
    response = client.post("/api/v1/repositories/9999/cancel")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"
