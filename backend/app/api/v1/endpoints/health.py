"""健康检查：用于确认服务与数据库连通。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import get_settings
from app.core.errors import success
from app.db.session import get_db

router = APIRouter(tags=["health"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/health", summary="健康检查")
def health(db: DbSession) -> dict:
    """返回服务与数据库状态。"""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:  # noqa: BLE001 - 健康检查需吞掉异常并如实上报
        database = "error"
    return success(
        {
            "status": "ok" if database == "ok" else "degraded",
            "app": settings.app_name,
            "version": __version__,
            "database": database,
        }
    )
