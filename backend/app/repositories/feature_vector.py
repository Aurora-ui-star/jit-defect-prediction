"""feature_vector 表的数据访问。与 commit 一对一，唯一键为 commit_id。"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select

from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES, FeatureSet, FeatureVector
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = (*FEATURE_NAMES, "feature_set", "semantic_vector")


def _feature_set_condition(feature_set: str | None, include_superset: bool):
    """构造特征集过滤条件。

    `kamei14` 读取视图包含带语义的样本（它们同样保存 14 维专家特征），
    否则只算过语义特征的仓库在纯专家视图下会显示 0 条；训练时再由
    `with_semantic` 决定是否真的把语义列喂给模型。
    """
    if feature_set is None:
        return None
    # 语义向量只落 `kamei14+semantic` 行；「仅语义」读同一个存储视图，只是训练时
    # 只用语义列，所以查询层要把它映射到组合特征集
    if feature_set == FeatureSet.SEMANTIC.value:
        feature_set = FeatureSet.KAMEI14_SEMANTIC.value
    if include_superset and feature_set == FeatureSet.KAMEI14.value:
        return FeatureVector.feature_set.in_(
            (FeatureSet.KAMEI14.value, FeatureSet.KAMEI14_SEMANTIC.value)
        )
    return FeatureVector.feature_set == feature_set


class FeatureVectorRepo(BaseRepo[FeatureVector]):
    """特征向量仓储。"""

    model = FeatureVector

    def get_by_commit(self, commit_id: int) -> FeatureVector | None:
        """按提交取其特征向量（一对一）。"""
        return self.session.scalar(
            select(FeatureVector).where(FeatureVector.commit_id == commit_id)
        )

    def list_by_repository(
        self,
        repository_id: int,
        *,
        feature_set: str | None = None,
        include_excluded: bool = False,
        include_superset: bool = False,
    ) -> Sequence[tuple[FeatureVector, Commit]]:
        """按提交时间升序返回某仓库的特征向量及其提交（一次查询带出，避免 N+1）。

        指定 `feature_set` 时只返回该特征集下的向量——两类特征集可能各有独立
        计算过程，导出时不能把两种口径的行混在一起。清洗标记为排除的样本默认
        不返回；统计「清洗前」分布时传 `include_excluded=True`。
        """
        stmt = (
            select(FeatureVector, Commit)
            .join(Commit, FeatureVector.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id)
            .order_by(Commit.committed_at, Commit.id)
        )
        condition = _feature_set_condition(feature_set, include_superset)
        if condition is not None:
            stmt = stmt.where(condition)
        if not include_excluded:
            stmt = stmt.where(FeatureVector.is_excluded.is_(False))
        return [tuple(row) for row in self.session.execute(stmt).all()]

    def list_all_labeled(
        self, *, feature_set: str | None = None, include_superset: bool = False
    ) -> Sequence[tuple[FeatureVector, Commit]]:
        """跨仓库返回全部已标注且未被排除的特征向量（全局模型训练用）。"""
        stmt = (
            select(FeatureVector, Commit)
            .join(Commit, FeatureVector.commit_id == Commit.id)
            .where(Commit.is_defect_introducing.is_not(None))
            .where(FeatureVector.is_excluded.is_(False))
            .order_by(Commit.committed_at, Commit.id)
        )
        condition = _feature_set_condition(feature_set, include_superset)
        if condition is not None:
            stmt = stmt.where(condition)
        return [tuple(row) for row in self.session.execute(stmt).all()]

    def _filtered_stmt(
        self,
        repository_id: int,
        *,
        feature_set: str | None,
        labeled_only: bool,
        defects_only: bool = False,
        include_excluded: bool = False,
        include_superset: bool = False,
    ):
        """构造「某仓库的特征 + 提交」过滤条件（列表、统计共用）。"""
        stmt = (
            select(FeatureVector, Commit)
            .join(Commit, FeatureVector.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id)
        )
        condition = _feature_set_condition(feature_set, include_superset)
        if condition is not None:
            stmt = stmt.where(condition)
        if not include_excluded:
            stmt = stmt.where(FeatureVector.is_excluded.is_(False))
        if labeled_only or defects_only:
            stmt = stmt.where(Commit.is_defect_introducing.is_not(None))
        if defects_only:
            stmt = stmt.where(Commit.is_defect_introducing.is_(True))
        return stmt

    def page_by_repository(
        self,
        repository_id: int,
        *,
        feature_set: str | None = None,
        labeled_only: bool = False,
        offset: int = 0,
        limit: int = 20,
        include_superset: bool = False,
    ) -> list[tuple[FeatureVector, Commit]]:
        """分页返回某仓库的特征向量与提交，按提交时间升序（数据集页用）。"""
        stmt = (
            self._filtered_stmt(
                repository_id,
                feature_set=feature_set,
                labeled_only=labeled_only,
                include_superset=include_superset,
            )
            .order_by(Commit.committed_at, Commit.id)
            .offset(offset)
            .limit(limit)
        )
        return [(row[0], row[1]) for row in self.session.execute(stmt).all()]

    def count_by_repository(
        self,
        repository_id: int,
        *,
        feature_set: str | None = None,
        labeled_only: bool = False,
        defects_only: bool = False,
        include_superset: bool = False,
    ) -> int:
        """统计某仓库的特征行数，可按已标注 / 缺陷过滤。"""
        base = self._filtered_stmt(
            repository_id,
            feature_set=feature_set,
            labeled_only=labeled_only,
            defects_only=defects_only,
            include_superset=include_superset,
        )
        stmt = select(func.count()).select_from(base.subquery())
        return int(self.session.scalar(stmt) or 0)

    def upsert(self, feature_vector: FeatureVector) -> FeatureVector:
        """按 commit_id 幂等写入：重复计算覆盖既有特征，不产生重复行。"""
        existing = self.get_by_commit(feature_vector.commit_id)
        if existing is None:
            return self.add(feature_vector)
        self.merge_fields(existing, feature_vector, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
