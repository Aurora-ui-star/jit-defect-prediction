"""把计算好的特征幂等写入数据库。

离线分析层只写数据库；幂等由仓储层的 upsert 保证（唯一键为 commit_id）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy import Boolean, Integer
from sqlalchemy.orm import Session

from app.core.feature_sets import (
    KAMEI14,
    SEMANTIC,
    atomic_feature_sets,
    feature_set_from_atoms,
)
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
    *,
    semantic_vector: Sequence[float] | None = None,
    feature_set: str | None = None,
) -> FeatureVector:
    """幂等写入某提交的特征向量，并按「已有原子 ∪ 本次写入原子」合并特征集标识。

    只写 14 维时保留已有语义向量，只写语义时保留已有 14 维列，不因单次写入
    把另一侧原子抹掉；组合特征集标识按合并后的原子重新推导。
    """
    repo = FeatureVectorRepo(session)
    existing = repo.get_by_commit(commit_id)

    kwargs = feature_vector_kwargs(features)
    atoms: list[str] = atomic_feature_sets(existing.feature_set) if existing else []
    if kwargs and KAMEI14 not in atoms:
        atoms.append(KAMEI14)
    if semantic_vector is not None:
        if SEMANTIC not in atoms:
            atoms.append(SEMANTIC)
        kwargs["semantic_vector"] = list(semantic_vector)
    if feature_set is not None:
        for atom in atomic_feature_sets(feature_set):
            if atom not in atoms:
                atoms.append(atom)
    if not atoms:
        atoms.append(KAMEI14)
    kwargs["feature_set"] = feature_set_from_atoms(atoms)

    entity = FeatureVector(commit_id=commit_id, **kwargs)
    persisted = repo.upsert(entity)
    session.commit()
    return persisted
