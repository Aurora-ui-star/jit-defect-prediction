"""prediction —— 模型对提交的预测结果与风险因素。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntFK, BigIntPK

if TYPE_CHECKING:
    from app.models.commit import Commit
    from app.models.model_run import ModelRun


class RiskLevel(StrEnum):
    """风险等级。

    提交级判定只有 HIGH / LOW 两档（≥ 阈值即有缺陷）。
    ``MEDIUM`` 不再出现在提交级预测里，仅保留给行级可疑度
    （见 :mod:`app.services.localization` 的 ``MEDIUM_THRESHOLD``），
    避免改动既有的行级分级逻辑。
    """

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


def classify_risk(probability: float, threshold: float = 0.5) -> RiskLevel:
    """按缺陷概率判定「有缺陷 / 无缺陷」；边界值归入有缺陷。"""
    if probability >= threshold:
        return RiskLevel.HIGH
    return RiskLevel.LOW


class Prediction(Base):
    """一条预测结果；同一提交与同一模型只保留一条。"""

    __tablename__ = "prediction"
    __table_args__ = (
        UniqueConstraint("commit_id", "model_run_id", name="uq_prediction_commit_model"),
        Index("ix_prediction_risk_probability", "risk_probability"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    commit_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("commit.id", ondelete="CASCADE"), nullable=False
    )
    model_run_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("model_run.id", ondelete="CASCADE"), nullable=False
    )
    risk_probability: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    top_factors: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    attributions: Mapped[dict[str, list[dict[str, Any]]] | None] = mapped_column(JSON)
    """按 XAI 方法缓存的归因结果：``{"shap": [...], "lime": [...]}``。

    ``top_factors`` 保留并镜像默认方法的结果，供既有读取方（修复建议）使用。
    """
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    commit: Mapped[Commit] = relationship(back_populates="predictions")
    model_run: Mapped[ModelRun] = relationship(back_populates="predictions")

    def __repr__(self) -> str:
        return f"<Prediction commit_id={self.commit_id} p={self.risk_probability:.2f}>"
