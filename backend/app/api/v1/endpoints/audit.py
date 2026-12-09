"""审计日志查询（P3）。

只返回当前账号自己的记录；按时间倒序，可按动作过滤。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.errors import success
from app.db.session import get_db
from app.models.audit_log import AuditLog

router = APIRouter(tags=["audit"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/audit-logs", summary="查询审计日志")
def list_audit_logs(
    db: DbSession,
    principal: PrincipalDep,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    action: Annotated[str | None, Query(max_length=48)] = None,
) -> dict:
    """当前账号的审计记录，最新在前。"""
    stmt = select(AuditLog).where(AuditLog.owner_id == principal.user_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    rows = db.scalars(stmt.offset((page - 1) * size).limit(size)).all()
    count_stmt = (
        select(func.count()).select_from(AuditLog).where(AuditLog.owner_id == principal.user_id)
    )
    if action:
        count_stmt = count_stmt.where(AuditLog.action == action)
    total = db.scalar(count_stmt)
    items = [
        {
            "id": row.id,
            "action": row.action,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "detail": row.detail,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
    return success({"total": total or 0, "items": items})


__all__ = ["router"]
