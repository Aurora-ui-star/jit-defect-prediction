"""feature_vector 表的数据访问。与 commit 一对一，唯一键为 commit_id。"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select

from app.models.commit import Commit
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

    def list_by_repository(
        self, repository_id: int, *, feature_set: str | None = None
    ) -> Sequence[tuple[FeatureVector, Commit]]:
        """按提交时间升序返回某仓库的特征向量及其提交（一次查询带出，避免 N+1）。

        指定 `feature_set` 时只返回该特征集下的向量——两类特征集可能各有独立
        计算过程，导出时不能把两种口径的行混在一起。
        """
        stmt = (
            select(FeatureVector, Commit)
            .join(Commit, FeatureVector.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id)
            .order_by(Commit.committed_at, Commit.id)
        )
        if feature_set is not None:
            stmt = stmt.where(FeatureVector.feature_set == feature_set)
        return [tuple(row) for row in self.session.execute(stmt).all()]

    def upsert(self, feature_vector: FeatureVector) -> FeatureVector:
        """按 commit_id 幂等写入：重复计算覆盖既有特征，不产生重复行。"""
        existing = self.get_by_commit(feature_vector.commit_id)
        if existing is None:
            return self.add(feature_vector)
        self.merge_fields(existing, feature_vector, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
