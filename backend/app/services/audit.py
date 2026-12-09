"""审计记录写入。

调用方在业务动作成功后调用 `record(...)`，失败不影响主流程（审计是旁路）。
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)


def record(
    session: Session,
    *,
    owner_id: int | None,
    action: str,
    target_type: str,
    target_id: str | int | None = None,
    detail: dict | None = None,
) -> AuditLog | None:
    """写一条审计记录；落库失败只记日志，不抛给调用方。"""
    try:
        entry = AuditLog(
            owner_id=owner_id,
            action=action,
            target_type=target_type,
            target_id=None if target_id is None else str(target_id),
            detail=detail,
        )
        session.add(entry)
        session.flush()
        return entry
    except Exception:  # noqa: BLE001 - 审计失败不阻断业务
        logger.exception("写审计记录失败：action=%s target=%s", action, target_type)
        return None
