"""数据库引擎与会话。

生产环境使用 MySQL 8（utf8mb4）；单元测试使用 SQLite 内存库。
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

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
    if url.startswith("sqlite"):
        if ":memory:" in url:
            kwargs["connect_args"] = {"check_same_thread": False}
            kwargs["poolclass"] = StaticPool
        else:
            # 文件型 SQLite：确保库文件所在目录存在，否则连接时报 unable to open database file
            _ensure_sqlite_parent_dir(url)
    elif url.startswith("mysql"):
        # MySQL 默认 sort_buffer_size 仅 256 KB，而 commit 表带 file_diffs 等宽 JSON 列，
        # 按提交时间排序几百行就会报 1038「Out of sort memory」。这里把会话级缓冲抬到
        # 16 MB（默认值不动，只影响本应用连接），避免分析大仓库时整条管线失败。
        kwargs["connect_args"] = {"init_command": "SET SESSION sort_buffer_size = 16777216"}
        # 多 worker 部署时每个进程各持一份连接池：放大池子上限，
        # 避免 4 个 uvicorn worker × 默认 5 连接把并发压在连接等待上。
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
    return create_engine(url, **kwargs)


def _ensure_sqlite_parent_dir(url: str) -> None:
    """为文件型 SQLite 的库文件创建父目录（内存库与相对文件名无需处理）。"""
    path = url.split("///", 1)[-1].split("?", 1)[0]
    if not path or path.startswith(":memory:"):
        return
    candidate = Path(path)
    if candidate.name and str(candidate.parent) not in ("", "."):
        candidate.parent.mkdir(parents=True, exist_ok=True)


engine: Engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：提供请求级数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
