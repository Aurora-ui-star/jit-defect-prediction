"""把计算好的特征幂等写入数据库。

离线分析层只写数据库；幂等由仓储层的 upsert 保证（唯一键为 commit_id）。
"""

from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy import Boolean, Integer
from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureVector
from app.offline.features import FEATURE_TO_COLUMN
from app.repositories import FeatureVectorRepo


def feature_vector_kwargs(features: Mapping[str, float]) -> dict[str, object]:
    """把特征字典映射为 feature_vector 的列名，并按列类型收敛取值。"""
    columns = FeatureVector.__table__.columns
    kwargs: dict[str, object] = {}
    for name, column_name in FEATURE_TO_COLUMN.items():
        if name not in features:
            continue
        value = features[name]
        column_type = columns[column_name].type
        if isinstance(column_type, Boolean):
            kwargs[column_name] = bool(value)
        elif isinstance(column_type, Integer):
            kwargs[column_name] = int(round(value))
        else:
            kwargs[column_name] = float(value)
    return kwargs


def save_features(
    session: Session,
    commit_id: int,
    features: Mapping[str, float],
) -> FeatureVector:
    """幂等写入某提交的特征向量：重复计算只覆盖既有行，不产生重复。"""
    entity = FeatureVector(commit_id=commit_id, **feature_vector_kwargs(features))
    persisted = FeatureVectorRepo(session).upsert(entity)
    session.commit()
    return persisted
