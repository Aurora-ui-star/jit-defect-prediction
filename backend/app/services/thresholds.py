"""A3 风险阈值：仓库级阈值读取与存量预测重分级。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commit import Commit
from app.models.prediction import Prediction, classify_risk
from app.models.repository import Repository


def thresholds_for(repository: Repository) -> tuple[float, float]:
    """返回仓库生效的 (high, medium)：未配置时回落到全局设置。"""
    settings = get_settings()
    high = (
        repository.threshold_high
        if repository.threshold_high is not None
        else settings.risk_threshold_high
    )
    medium = (
        repository.threshold_medium
        if repository.threshold_medium is not None
        else settings.risk_threshold_medium
    )
    return float(high), float(medium)


def regrade_repository_predictions(
    session: Session, repository: Repository, high: float, medium: float
) -> int:
    """按新阈值重算该仓库全部存量预测的风险等级，返回更新条数。"""
    stmt = (
        select(Prediction)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository.id)
    )
    predictions = list(session.scalars(stmt))
    for prediction in predictions:
        prediction.risk_level = classify_risk(
            prediction.risk_probability, high=high, medium=medium
        ).value
    session.commit()
    return len(predictions)
