"""缺陷阈值：仓库级阈值读取与存量预测重分级（二分类）。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commit import Commit
from app.models.prediction import Prediction, classify_risk
from app.models.repository import Repository


def threshold_for(repository: Repository) -> float:
    """返回仓库生效的缺陷阈值：未配置时回落到全局默认 0.5。"""
    if repository.defect_threshold is not None:
        return float(repository.defect_threshold)
    return float(get_settings().defect_threshold)


def regrade_repository_predictions(
    session: Session, repository: Repository, threshold: float
) -> int:
    """按新阈值重算该仓库全部存量预测的风险等级，返回更新条数。"""
    stmt = (
        select(Prediction)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository.id)
    )
    predictions = list(session.scalars(stmt))
    for prediction in predictions:
        prediction.risk_level = classify_risk(prediction.risk_probability, threshold).value
    session.commit()
    return len(predictions)
