"""model_run —— 每次模型训练与评估的记录。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK
from app.models.feature_vector import FeatureSet

if TYPE_CHECKING:
    from app.models.prediction import Prediction
    from app.models.training_epoch import TrainingEpoch


class ModelType(StrEnum):
    """候选模型类型：经典机器学习 4 种 + 深度学习 4 种。"""

    LOGISTIC = "logistic"
    RANDOM_FOREST = "random_forest"
    XGBOOST = "xgboost"
    NAIVE_BAYES = "naive_bayes"
    DNN = "dnn"
    LSTM = "lstm"
    CNN = "cnn"
    TRANSFORMER = "transformer"


class ModelRun(Base):
    """一次训练产出的模型及其评估指标。"""

    __tablename__ = "model_run"
    __table_args__ = (Index("ix_model_run_trained_at", "trained_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    model_type: Mapped[str] = mapped_column(String(40), nullable=False)
    feature_set: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FeatureSet.KAMEI14.value
    )
    trained_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    # effort-unaware 指标（见 OpenSpec `model-training`）
    auc: Mapped[float | None] = mapped_column(Float)
    f1: Mapped[float | None] = mapped_column(Float)
    precision: Mapped[float | None] = mapped_column(Float)
    mcc: Mapped[float | None] = mapped_column(Float)

    # effort-aware 指标
    recall_at_20pct_loc: Mapped[float | None] = mapped_column(Float)
    popt: Mapped[float | None] = mapped_column(Float)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # 模型归属：每个仓库独立建模（参考 CodeScene 的做法）；
    # NULL 表示跨仓库的全局模型，为将来切换预留
    repository_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("repository.id", ondelete="SET NULL"), index=True
    )

    # 训练批次（A1）：同一批训练出的模型共享一个 batch_id；
    # config 存本次训练配置（feature_set / models / train_ratio / 超参 / 切分）。
    batch_id: Mapped[str | None] = mapped_column(String(36), index=True)
    config: Mapped[dict | None] = mapped_column(JSON)
    #: 测试集打分：``{"labels": [...], "scores": [...]}``，供按风险阈值重算 F1/Precision/Recall（C8）。
    #: 本列之前训练的模型为 NULL，读取时回落 ``f1`` / ``precision`` 存值。
    test_scores: Mapped[dict | None] = mapped_column(JSON)
    #: PENDING / RUNNING / DONE / FAILED
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DONE")
    error: Mapped[str | None] = mapped_column(Text)

    predictions: Mapped[list[Prediction]] = relationship(back_populates="model_run")
    epochs: Mapped[list[TrainingEpoch]] = relationship(
        back_populates="model_run", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<ModelRun {self.model_type} active={self.is_active} auc={self.auc}>"
