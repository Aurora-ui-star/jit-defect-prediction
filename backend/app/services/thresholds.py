"""缺陷阈值：全局阈值读取、写入与存量预测重分级（二分类）。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.config import get_settings
from app.models.prediction import Prediction, classify_risk
from app.models.repository import Repository
from app.models.system_setting import SystemSetting

GLOBAL_THRESHOLD_KEY = "defect_threshold"


def threshold_for(repository: Repository) -> float:
    """返回仓库生效的缺陷阈值：仓库未配置时读取系统级设置。"""
    if repository.defect_threshold is not None:
        return float(repository.defect_threshold)
    session = object_session(repository)
    if session is not None:
        stored = session.get(SystemSetting, GLOBAL_THRESHOLD_KEY)
        if stored is not None:
            try:
                return float(stored.value)
            except ValueError:
                pass
    return float(get_settings().defect_threshold)


def current_threshold(session: Session) -> float:
    """返回系统当前的缺陷阈值：优先系统设置，其次兼容旧的仓库字段。"""
    stored = session.get(SystemSetting, GLOBAL_THRESHOLD_KEY)
    if stored is not None:
        try:
            return float(stored.value)
        except ValueError:
            pass
    value = session.scalars(
        select(Repository.defect_threshold)
        .where(Repository.defect_threshold.is_not(None))
        .order_by(Repository.id)
        .limit(1)
    ).first()
    if value is None:
        return float(get_settings().defect_threshold)
    return float(value)


def regrade_all_predictions(session: Session, threshold: float) -> int:
    """按阈值重算全部存量预测的风险等级，返回更新条数。"""
    predictions = list(session.scalars(select(Prediction)))
    for prediction in predictions:
        prediction.risk_level = classify_risk(prediction.risk_probability, threshold).value
    session.commit()
    return len(predictions)


def apply_global_threshold(session: Session, threshold: float) -> tuple[int, int]:
    """保存系统级阈值、同步到所有仓库并重算预测，返回 (仓库数, 更新预测数)。"""
    setting = session.get(SystemSetting, GLOBAL_THRESHOLD_KEY)
    if setting is None:
        session.add(SystemSetting(key=GLOBAL_THRESHOLD_KEY, value=str(threshold)))
    else:
        setting.value = str(threshold)
    repositories = list(session.scalars(select(Repository)))
    for repository in repositories:
        repository.defect_threshold = threshold
    session.commit()
    return len(repositories), regrade_all_predictions(session, threshold)
