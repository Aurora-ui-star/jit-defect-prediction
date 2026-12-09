"""租户隔离：两个账号之间仓库、数据集、模型互不可见。

覆盖 `openspec/changes/add-tenant-isolation` 的主要场景：

- 别人的仓库按「不存在」处理（404），不是 403；
- 仓库列表只返回自己的；
- 同一个 URL 两个账号可以各接一次；
- 上传的数据集只对本人可见，内置数据集对所有人只读；
- 别人的模型不能用来预测、也不能删除。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db
from app.core.security import create_token, hash_password
from app.main import create_app
from app.models.dataset import Dataset
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.models.user import User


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
def two_users(session: Session) -> tuple[User, User]:
    """两个普通账号，各有一个仓库。"""
    alice = _make_user(session, "alice")
    bob = _make_user(session, "bob")
    session.add_all(
        [
            Repository(
                url="https://github.com/psf/requests",
                owner_id=alice.id,
                status="DONE",
                sequence_no=1,
            ),
            Repository(
                url="https://github.com/pallets/click",
                owner_id=bob.id,
                status="DONE",
                sequence_no=2,
            ),
        ]
    )
    session.commit()
    return alice, bob


@pytest.fixture()
def alice_api(engine: Engine, two_users: tuple[User, User]) -> Iterator[TestClient]:
    yield from _make_api(engine, two_users[0])


@pytest.fixture()
def bob_api(engine: Engine, two_users: tuple[User, User]) -> Iterator[TestClient]:
    yield from _make_api(engine, two_users[1])


def _repository_ids(session: Session) -> dict[str, int]:
    rows = session.query(Repository).all()
    return {row.url.rsplit("/", 1)[-1]: row.id for row in rows}


def test_repository_list_only_returns_own(
    session: Session, alice_api: TestClient, bob_api: TestClient
) -> None:
    alice_data = alice_api.get("/api/v1/repositories").json()["data"]
    bob_data = bob_api.get("/api/v1/repositories").json()["data"]

    assert alice_data["total"] == 1
    assert alice_data["items"][0]["url"] == "https://github.com/psf/requests"
    assert bob_data["total"] == 1
    assert bob_data["items"][0]["url"] == "https://github.com/pallets/click"


def test_cross_tenant_repository_is_404(session: Session, alice_api: TestClient) -> None:
    ids = _repository_ids(session)
    response = alice_api.get(f"/api/v1/repositories/{ids['click']}")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_same_url_can_be_registered_by_two_accounts(
    engine: Engine, session: Session, two_users: tuple[User, User]
) -> None:
    alice, bob = two_users
    shared = "https://github.com/encode/httpx"
    session.add(Repository(url=shared, owner_id=alice.id, status="DONE", sequence_no=3))
    session.add(Repository(url=shared, owner_id=bob.id, status="DONE", sequence_no=4))
    session.commit()

    count = session.query(Repository).filter(Repository.url == shared).count()
    assert count == 2


def test_dataset_visible_to_owner_only(
    engine: Engine, session: Session, two_users: tuple[User, User]
) -> None:
    alice, bob = two_users
    own_dataset = Dataset(dataset_key="upload-alice", name="alice 的样本", owner_id=alice.id)
    session.add(own_dataset)
    session.commit()
    session.refresh(own_dataset)

    bob_client = next(_make_api(engine, bob))
    listed = bob_client.get("/api/v1/datasets").json()["data"]
    keys = {item["dataset_key"] for item in listed["items"]}
    assert "upload-alice" not in keys

    response = bob_client.get(f"/api/v1/datasets/{own_dataset.id}/samples")
    assert response.status_code == 404

    delete = bob_client.delete(f"/api/v1/datasets/{own_dataset.id}")
    assert delete.status_code == 404


def test_builtin_dataset_is_read_only(
    engine: Engine, session: Session, two_users: tuple[User, User]
) -> None:
    alice = two_users[0]
    builtin = Dataset(dataset_key="kamei2013_jit", name="内置 Kamei", owner_id=None)
    session.add(builtin)
    session.commit()
    session.refresh(builtin)

    alice_client = next(_make_api(engine, alice))
    response = alice_client.delete(f"/api/v1/datasets/{builtin.id}")

    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_other_users_model_cannot_be_used(
    engine: Engine, session: Session, two_users: tuple[User, User]
) -> None:
    alice, bob = two_users
    ids = _repository_ids(session)
    foreign_model = ModelRun(
        name="foreign-model",
        model_type="logistic",
        feature_set="kamei14",
        status="DONE",
        repository_id=ids["click"],
        owner_id=bob.id,
        auc=0.8,
    )
    session.add(foreign_model)
    session.commit()
    session.refresh(foreign_model)

    alice_client = next(_make_api(engine, alice))
    response = alice_client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": foreign_model.id, "repository_id": ids["requests"]},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "MODEL_RUN_NOT_FOUND"


def test_tenancy_can_be_disabled(engine: Engine, session: Session, two_users, monkeypatch) -> None:
    """开关关闭时退回旧行为：所有仓库都可见。"""
    from app.core import config

    monkeypatch.setattr(config.get_settings(), "tenancy_enabled", False, raising=False)
    alice = two_users[0]
    alice_client = next(_make_api(engine, alice))

    data = alice_client.get("/api/v1/repositories").json()["data"]
    assert data["total"] == 2
