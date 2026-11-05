"""测试夹具：SQLite 内存库 + FastAPI 测试客户端。

加登录后（B1），`client` 默认带一个测试用户与 token，保证既有业务用例无需逐个
改请求头；需要验证未登录行为的用例使用 `anon_client`。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import create_token, hash_password
from app.db.base import Base
from app.db.session import build_engine, get_db
from app.main import create_app
from app.models.user import User

MEMORY_URL = "sqlite+pysqlite:///:memory:"

TEST_USERNAME = "tester"
TEST_PASSWORD = "tester-password"


def _override_db(engine: Engine):
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Iterator[Session]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    return factory, override_get_db


@pytest.fixture()
def engine() -> Iterator[Engine]:
    eng = build_engine(Settings(database_url=MEMORY_URL))
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine: Engine) -> Iterator[Session]:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as s:
        yield s


@pytest.fixture()
def client(engine: Engine) -> Iterator[TestClient]:
    """已登录的客户端：创建测试用户并带上 Bearer token。"""
    app = create_app()
    factory, override_get_db = _override_db(engine)
    app.dependency_overrides[get_db] = override_get_db

    with factory() as db:
        user = User(
            username=TEST_USERNAME,
            password_hash=hash_password(TEST_PASSWORD),
            display_name="测试用户",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_token(user.id)

    with TestClient(app) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


@pytest.fixture()
def anon_client(engine: Engine) -> Iterator[TestClient]:
    """未登录的客户端，用于验证 401。"""
    app = create_app()
    _, override_get_db = _override_db(engine)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
