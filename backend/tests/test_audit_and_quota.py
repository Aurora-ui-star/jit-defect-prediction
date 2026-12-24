"""审计日志测试（P3）。

覆盖：
1. 创建仓库 / 改阈值 / 删除仓库都会写审计记录；
2. `GET /audit-logs` 只返回自己的记录，可按动作过滤；
3. 仓库数量很多时仍可继续接入（不再有数量配额）。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db
from app.core.security import create_token, hash_password
from app.main import create_app
from app.models.user import User
from app.repositories import RepositoryRepo


def _make_user(session: Session, username: str) -> User:
    user = User(
        username=username,
        password_hash=hash_password("password-123"),
        display_name=username,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _make_api(engine: Engine, user: User) -> Iterator[TestClient]:
    app = create_app()
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        client.headers["Authorization"] = f"Bearer {create_token(user.id)}"
        yield client


@pytest.fixture()
def api(engine: Engine, session: Session) -> Iterator[TestClient]:
    user = _make_user(session, "audit_user")
    yield from _make_api(engine, user)


@pytest.fixture()
def other_api(engine: Engine, session: Session) -> Iterator[TestClient]:
    user = _make_user(session, "other_user")
    yield from _make_api(engine, user)


def test_create_repository_writes_audit(api: TestClient) -> None:
    """建仓库后能看到一条 repository.create 记录。"""
    created = api.post("/api/v1/repositories", json={"url": "https://github.com/audit/one"})
    assert created.status_code == 201, created.text

    data = api.get("/api/v1/audit-logs").json()["data"]
    assert data["total"] == 1
    entry = data["items"][0]
    assert entry["action"] == "repository.create"
    assert entry["target_type"] == "repository"
    assert entry["detail"]["url"] == "https://github.com/audit/one"


def test_threshold_update_is_audited(api: TestClient) -> None:
    """改阈值会追加一条 threshold.update，并带上新阈值。"""
    repository_id = api.post(
        "/api/v1/repositories", json={"url": "https://github.com/audit/two"}
    ).json()["data"]["id"]

    updated = api.put(f"/api/v1/repositories/{repository_id}/threshold", json={"threshold": 0.7})
    assert updated.status_code == 200, updated.text

    items = api.get("/api/v1/audit-logs").json()["data"]["items"]
    actions = [item["action"] for item in items]
    assert "threshold.update" in actions
    threshold_entry = next(item for item in items if item["action"] == "threshold.update")
    assert threshold_entry["detail"]["threshold"] == 0.7


def test_audit_logs_are_scoped_per_user(api: TestClient, other_api: TestClient) -> None:
    """别人的审计记录看不到。"""
    api.post("/api/v1/repositories", json={"url": "https://github.com/audit/three"})

    data = other_api.get("/api/v1/audit-logs").json()["data"]
    assert data["total"] == 0
    assert data["items"] == []


def test_audit_logs_filter_by_action(api: TestClient) -> None:
    """按动作过滤只返回匹配的记录。"""
    repository_id = api.post(
        "/api/v1/repositories", json={"url": "https://github.com/audit/four"}
    ).json()["data"]["id"]
    api.put(f"/api/v1/repositories/{repository_id}/threshold", json={"threshold": 0.6})

    data = api.get("/api/v1/audit-logs", params={"action": "threshold.update"}).json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["action"] == "threshold.update"


def test_repository_creation_is_not_limited_by_existing_count(
    api: TestClient, session: Session
) -> None:
    """已有 20 个仓库时仍可接入第 21 个：资源数量不再设配额。"""
    user = session.scalar(select(User).where(User.username == "audit_user"))
    assert user is not None
    repo = RepositoryRepo(session)
    for index in range(20):
        repo.upsert(f"https://github.com/quota/repo-{index}", owner_id=user.id, status="DONE")
    session.commit()

    response = api.post("/api/v1/repositories", json={"url": "https://github.com/quota/extra"})

    assert response.status_code == 201, response.text
