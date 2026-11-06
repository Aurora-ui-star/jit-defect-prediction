"""dataset_sample —— 用户上传 CSV 解析出的样本（B5）。

上传数据暂时独立于「仓库 → 提交 → 特征」链路：只记录提交哈希与标签，
等 A1 的独立训练入口落地后，再按提交哈希与仓库特征合并参与训练。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntFK, BigIntPK


class DatasetSample(Base):
    """一条上传样本：提交哈希 + 标签（未给出标签时为 NULL）。"""

    __tablename__ = "dataset_sample"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("dataset.id", ondelete="CASCADE"), nullable=False, index=True
    )
    commit_hash: Mapped[str] = mapped_column(String(40), nullable=False)
    #: NULL 表示未标注；False 表示「未引入缺陷」，与 NULL 是两件事
    is_defect_introducing: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<DatasetSample {self.commit_hash[:8]} label={self.is_defect_introducing}>"
