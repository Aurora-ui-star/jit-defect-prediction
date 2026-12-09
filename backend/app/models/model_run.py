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
    __table_args__ = (
        Index("ix_model_run_trained_at", "trained_at"),
        Index("ix_model_run_deleted_at", "deleted_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    #: 归属账号；由发起训练的登录用户写入（worker 自动训练时沿用仓库归属）
    owner_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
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

    #: 软删除时间；非空表示已从列表与模型选择中隐藏（产物可能仍待清理）
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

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
    #: 评估完成时间；为空表示还没在评估页确认过。
    #:
    #: 训练只产出模型（predict_proba 可用、产物已落盘），指标要等用户到评估页
    #: 点「开始评估」才算——训练完自动算一堆指标，用户既不知道这些数是什么口径，
    #: 也不知道它们会不会影响已有结论。留成一次显式动作，责任边界才清楚。
    #: 老数据在迁移时按 trained_at 回填，视为已评估，不必重新点一遍。
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime)

    predictions: Mapped[list[Prediction]] = relationship(back_populates="model_run")
    epochs: Mapped[list[TrainingEpoch]] = relationship(
        back_populates="model_run", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<ModelRun {self.model_type} active={self.is_active} auc={self.auc}>"
