"""dataset —— 公开缺陷数据集的登记与导入状态。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK


class Dataset(Base):
    """一个公开缺陷数据集的导入登记。dataset_key 在租户内唯一。

    `owner_id` 为空表示内置 / 公开数据集：所有人可读、不可改、不可删。
    """

    __tablename__ = "dataset"
    __table_args__ = (UniqueConstraint("owner_id", "dataset_key", name="uq_dataset_owner_key"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    #: 归属账号；NULL = 内置公开数据集
    owner_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    dataset_key: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(255))
    label_scheme: Mapped[str | None] = mapped_column(String(40))
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_note: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<Dataset {self.dataset_key} n={self.sample_count}>"
