"""dataset_sample —— 用户上传 CSV 解析出的样本（B5）。

上传的样本有两种形态：
- 只给出提交哈希与标签：仅用于登记与统计，不能独立训练；
- 同时给出提交时间与 14 维特征（如 Kamei 原始 CSV）：可以直接训练模型。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntFK, BigIntPK


class DatasetSample(Base):
    """一条上传样本：提交哈希 + 标签（未给出标签时为 NULL），可选时间与特征。"""

    __tablename__ = "dataset_sample"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("dataset.id", ondelete="CASCADE"), nullable=False, index=True
    )
    commit_hash: Mapped[str] = mapped_column(String(40), nullable=False)
    #: NULL 表示未标注；False 表示「未引入缺陷」，与 NULL 是两件事
    is_defect_introducing: Mapped[bool | None] = mapped_column(Boolean)
    #: 提交时间（CSV 里有提交时间列时才有）；用于按时间切分训练/测试集
    committed_at: Mapped[datetime | None] = mapped_column(DateTime)
    #: 提交作者（CSV 里有作者列时才有）；只用于样本预览展示
    author: Mapped[str | None] = mapped_column(String(80))
    #: 14 维 Kamei 特征（CSV 里能识别出特征列时才有）；用于脱离仓库独立训练
    features: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<DatasetSample {self.commit_hash[:8]} label={self.is_defect_introducing}>"
