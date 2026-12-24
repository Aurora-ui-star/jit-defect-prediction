"""缺陷阈值：全局阈值读取、写入与存量预测重分级（二分类）。

阈值按账号生效：一个账号改阈值，只影响他自己的仓库与预测，
不会把别人的结论一起改掉。

阈值同时持久化到 `user_setting`（键 ``defect_threshold``）：
没有仓库的账号也能保存阈值，新建首个仓库时由 ``current_threshold`` 继承（U27）。
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.commit import Commit
from app.models.prediction import Prediction, classify_risk
from app.models.repository import Repository
from app.repositories import UserSettingRepo
from app.tenancy import tenancy_enabled

#: 阈值在 `user_setting` 表中的键名；无仓库时也持久化，新建仓库继承
THRESHOLD_SETTING_KEY = "defect_threshold"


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


def _stored_threshold(session: Session, owner_id: int) -> float | None:
    """读取账号级阈值设置（user_setting）；未保存过或值损坏时返回 None。"""
    raw = UserSettingRepo(session).get_all(owner_id).get(THRESHOLD_SETTING_KEY)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def current_threshold(session: Session, owner_id: int | None = None) -> float:
    """返回该账号当前的缺陷阈值。

    优先读账号级设置（无仓库时保存的那个值），其次取任一仓库上保存的值
    （兼容只写过仓库的旧数据），都没有则用默认 0.5。
    """
    if owner_id is not None:
        stored = _stored_threshold(session, owner_id)
        if stored is not None:
            return stored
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
    """保存该账号的阈值并重算其预测，返回 (仓库数, 更新预测数)。

    先写入账号级设置（`user_setting`）——这样即使账号还没有任何仓库，阈值也保存得住，
    之后新建的仓库由 `current_threshold` 继承；再同步到该账号已有仓库并重算存量预测。
    """
    if owner_id is not None:
        UserSettingRepo(session).merge(owner_id, {THRESHOLD_SETTING_KEY: str(threshold)})
    stmt = select(Repository)
    scope = _owner_scope(owner_id)
    if scope is not None:
        stmt = stmt.where(scope)
    repositories = list(session.scalars(stmt))
    for repository in repositories:
        repository.defect_threshold = threshold
    session.commit()
    return len(repositories), regrade_all_predictions(session, threshold, owner_id=owner_id)
