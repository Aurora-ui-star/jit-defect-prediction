"""数据集浏览与统计（B3）。

数据集页需要分页查看样本、看四个统计数字（总数 / 已标注 / 缺陷数 / 正例率），
后续还要看单个特征清洗前后的分布。本模块只做查询编排，不写数据库。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.feature_sets import KAMEI14, SEMANTIC, atomic_feature_sets
from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES, FeatureSet, FeatureVector
from app.models.repository import Repository
from app.repositories import FeatureVectorRepo


def _semantic_values(vector: FeatureVector, feature_set: str) -> list[float] | None:
    if SEMANTIC not in atomic_feature_sets(feature_set):
        return None
    values = vector.semantic_vector
    if values is None:
        return None
    return [float(value) for value in values]


def _feature_values(vector: FeatureVector, feature_set: str) -> dict[str, float]:
    atoms = atomic_feature_sets(feature_set)
    features: dict[str, float] = {}
    if KAMEI14 in atoms:
        for name in FEATURE_NAMES:
            value = getattr(vector, name)
            if value is not None:
                features[name] = float(value)
    if SEMANTIC in atoms:
        values = vector.semantic_vector
        if values is not None:
            for index, value in enumerate(values):
                features[f"s{index}"] = float(value)
    return features


@dataclass(frozen=True)
class SampleRow:
    """数据集页的一行：提交元数据 + 按所选特征集给出的特征。"""

    commit: Commit
    vector: FeatureVector
    requested_feature_set: str = FeatureSet.KAMEI14.value

    @property
    def feature_set(self) -> str:
        return self.vector.feature_set

    def features(self) -> dict[str, float]:
        return _feature_values(self.vector, self.requested_feature_set)

    def semantic_vector(self) -> list[float] | None:
        return _semantic_values(self.vector, self.requested_feature_set)


@dataclass(frozen=True)
class SamplePage:
    total: int
    page: int
    size: int
    items: list[SampleRow]


@dataclass(frozen=True)
class SampleStats:
    total: int
    labeled: int
    defects: int

    @property
    def positive_rate(self) -> float | None:
        """无已标注样本时返回 None，页面据此显示「无数据」而不是 0%。"""
        return self.defects / self.labeled if self.labeled else None


def list_samples(
    session: Session,
    repository: Repository,
    *,
    page: int = 1,
    size: int = 20,
    feature_set: str | None = None,
    labeled_only: bool = False,
) -> SamplePage:
    """分页查询某仓库已算出特征的样本，按提交时间升序。"""
    repo = FeatureVectorRepo(session)
    include_superset = feature_set == FeatureSet.KAMEI14.value
    total = repo.count_by_repository(
        repository.id,
        feature_set=feature_set,
        labeled_only=labeled_only,
        include_superset=include_superset,
    )
    page = max(page, 1)
    offset = (page - 1) * size
    rows = repo.page_by_repository(
        repository.id,
        feature_set=feature_set,
        labeled_only=labeled_only,
        offset=offset,
        limit=size,
        include_superset=include_superset,
    )
    return SamplePage(
        total=total,
        page=page,
        size=size,
        items=[
            SampleRow(
                commit=commit,
                vector=vector,
                requested_feature_set=feature_set or vector.feature_set,
            )
            for vector, commit in rows
        ],
    )


def sample_stats(
    session: Session, repository: Repository, *, feature_set: str | None = None
) -> SampleStats:
    """返回数据集页顶部的统计数字，可按特征集过滤。"""
    repo = FeatureVectorRepo(session)
    include_superset = feature_set == FeatureSet.KAMEI14.value
    return SampleStats(
        total=repo.count_by_repository(
            repository.id, feature_set=feature_set, include_superset=include_superset
        ),
        labeled=repo.count_by_repository(
            repository.id,
            feature_set=feature_set,
            labeled_only=True,
            include_superset=include_superset,
        ),
        defects=repo.count_by_repository(
            repository.id,
            feature_set=feature_set,
            defects_only=True,
            include_superset=include_superset,
        ),
    )


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
