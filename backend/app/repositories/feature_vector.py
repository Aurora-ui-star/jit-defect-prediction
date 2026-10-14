"""feature_vector 表的数据访问。与 commit 一对一，唯一键为 commit_id。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.feature_vector import FEATURE_NAMES, FeatureVector
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = (*FEATURE_NAMES, "feature_set", "semantic_vector")


class FeatureVectorRepo(BaseRepo[FeatureVector]):
    """特征向量仓储。"""

    model = FeatureVector

    def get_by_commit(self, commit_id: int) -> FeatureVector | None:
        """按提交取其特征向量（一对一）。"""
        return self.session.scalar(
            select(FeatureVector).where(FeatureVector.commit_id == commit_id)
        )

    def upsert(self, feature_vector: FeatureVector) -> FeatureVector:
        """按 commit_id 幂等写入：重复计算覆盖既有特征，不产生重复行。"""
        existing = self.get_by_commit(feature_vector.commit_id)
        if existing is None:
            return self.add(feature_vector)
        self.merge_fields(existing, feature_vector, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
