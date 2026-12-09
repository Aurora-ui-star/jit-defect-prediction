"""缺陷阈值：全局阈值读取、写入与存量预测重分级（二分类）。

阈值按账号生效：一个账号改阈值，只影响他自己的仓库与预测，
不会把别人的结论一起改掉。
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commit import Commit
from app.models.prediction import Prediction, classify_risk
from app.models.repository import Repository
from app.tenancy import tenancy_enabled


def threshold_for(repository: Repository) -> float:
    """返回仓库生效的缺陷阈值：未配置时回落到全局默认 0.5。"""
    if repository.defect_threshold is not None:
        return float(repository.defect_threshold)
    return float(get_settings().defect_threshold)


def _owner_scope(owner_id: int | None):
    """账号作用域：本人仓库，加上迁移前遗留的 owner_id 为空的行。"""
    if owner_id is None or not tenancy_enabled():
        return None
    return or_(Repository.owner_id == owner_id, Repository.owner_id.is_(None))


def current_threshold(session: Session, owner_id: int | None = None) -> float:
    """返回该账号当前的缺陷阈值（取任一仓库上保存的值，都没有则用默认 0.5）。"""
    stmt = select(Repository.defect_threshold).where(Repository.defect_threshold.is_not(None))
    scope = _owner_scope(owner_id)
    if scope is not None:
        stmt = stmt.where(scope)
    value = session.scalars(stmt.order_by(Repository.id).limit(1)).first()
    if value is None:
        return float(get_settings().defect_threshold)
    return float(value)


def regrade_all_predictions(
    session: Session, threshold: float, *, owner_id: int | None = None
) -> int:
    """按阈值重算存量预测的风险等级，返回更新条数。

    `owner_id` 非空时只重算该账号仓库下的预测。
    """
    stmt = select(Prediction)
    scope = _owner_scope(owner_id)
    if scope is not None:
        stmt = stmt.join(Commit, Commit.id == Prediction.commit_id).where(
            Commit.repository_id.in_(select(Repository.id).where(scope))
        )
    predictions = list(session.scalars(stmt))
    for prediction in predictions:
        prediction.risk_level = classify_risk(prediction.risk_probability, threshold).value
    session.commit()
    return len(predictions)


def apply_global_threshold(
    session: Session, threshold: float, *, owner_id: int | None = None
) -> tuple[int, int]:
    """把阈值写到该账号的所有仓库并重算其预测，返回 (仓库数, 更新预测数)。"""
    stmt = select(Repository)
    scope = _owner_scope(owner_id)
    if scope is not None:
        stmt = stmt.where(scope)
    repositories = list(session.scalars(stmt))
    for repository in repositories:
        repository.defect_threshold = threshold
    session.commit()
    return len(repositories), regrade_all_predictions(session, threshold, owner_id=owner_id)
