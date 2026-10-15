"""把计算好的特征幂等写入数据库。

离线分析层只写数据库；幂等由仓储层的 upsert 保证（唯一键为 commit_id）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy import Boolean, Integer
from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureVector
from app.offline.features import FEATURE_TO_COLUMN
from app.offline.semantic import feature_set_for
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
    *,
    semantic_vector: Sequence[float] | None = None,
    feature_set: str | None = None,
) -> FeatureVector:
    """幂等写入某提交的特征向量，并显式写入特征集标识（4.9 / D22）。

    有语义向量时落 `kamei14+semantic`，否则落 `kamei14`——不依赖列默认值。
    """
    kwargs = feature_vector_kwargs(features)
    kwargs["feature_set"] = feature_set or feature_set_for(semantic_vector).value
    if semantic_vector is not None:
        kwargs["semantic_vector"] = list(semantic_vector)
    entity = FeatureVector(commit_id=commit_id, **kwargs)
    persisted = FeatureVectorRepo(session).upsert(entity)
    session.commit()
    return persisted
