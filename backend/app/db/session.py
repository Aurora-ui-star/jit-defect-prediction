"""数据库引擎与会话。

生产环境使用 MySQL 8（utf8mb4）；单元测试使用 SQLite 内存库。
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings


def build_engine(settings: Settings | None = None) -> Engine:
    """按配置创建引擎；SQLite 内存库需固定连接以共享数据。"""
    settings = settings or get_settings()
    url = settings.database_url
    kwargs: dict[str, object] = {"echo": settings.database_echo, "future": True}
    if url.startswith("sqlite") and ":memory:" in url:
        kwargs["connect_args"] = {"check_same_thread": False}
        kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


engine: Engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：提供请求级数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
