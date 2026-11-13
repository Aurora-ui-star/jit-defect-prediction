"""cleaning_run —— 每次数据清洗的可追溯记录（A4）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntFK, BigIntPK


class CleaningRun(Base):
    """一次清洗：仓库、所选步骤、前后计数与执行时间。"""

    __tablename__ = "cleaning_run"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    repository_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("repository.id", ondelete="CASCADE"), nullable=False
    )
    #: 本次实际执行的步骤，如 ["dedupe", "drop_missing"]
    steps: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    #: 清洗前 {total, labeled, defects, inconsistent}
    before: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: 清洗后 {total, labeled, defects, inconsistent}
    after: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: 归一化统计（勾选 normalize 时才有）：方法、拟合口径与逐维前后均值 / 标准差
    normalization: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<CleaningRun repository={self.repository_id} steps={self.steps}>"
