"""dataset —— 公开缺陷数据集的登记与导入状态。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK


class Dataset(Base):
    """一个公开缺陷数据集的导入登记。dataset_key 全局唯一。"""

    __tablename__ = "dataset"
    __table_args__ = (UniqueConstraint("dataset_key", name="uq_dataset_key"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    dataset_key: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(255))
    label_scheme: Mapped[str | None] = mapped_column(String(40))
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 导入质量明细：保留原始行数与被跳过的行数，页面不必再解析 quality_note 文本。
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_invalid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_duplicate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    positives: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_note: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<Dataset {self.dataset_key} n={self.sample_count}>"
