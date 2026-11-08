"""training_epoch —— 一次训练中每个 epoch 的 loss 与验证 AUC（A1）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntFK, BigIntPK

if TYPE_CHECKING:
    from app.models.model_run import ModelRun


class TrainingEpoch(Base):
    """某个模型记录的一轮训练指标；经典模型没有逐轮概念，不会写本表。"""

    __tablename__ = "training_epoch"
    __table_args__ = (
        UniqueConstraint("model_run_id", "epoch", name="uq_training_epoch_run_epoch"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    model_run_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("model_run.id", ondelete="CASCADE"), nullable=False, index=True
    )
    epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    loss: Mapped[float | None] = mapped_column(Float)
    val_auc: Mapped[float | None] = mapped_column(Float)

    model_run: Mapped[ModelRun] = relationship(back_populates="epochs")

    def __repr__(self) -> str:
        return f"<TrainingEpoch run={self.model_run_id} epoch={self.epoch}>"
