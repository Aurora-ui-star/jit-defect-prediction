"""prediction 表的数据访问。唯一键为 (commit_id, model_run_id)。"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.prediction import Prediction
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = ("risk_probability", "risk_level", "top_factors")

#: 审查效率排序：按「每行代码的缺陷风险」降序（effort-aware）。
SORT_EFFORT_AWARE = "effort_aware"

#: 列表排序方式到排序字段的映射（与 API-03 的 sort 取值一致）。
_SORT_COLUMNS = {
    "risk_desc": Prediction.risk_probability.desc(),
    "time_desc": Commit.committed_at.desc(),
}


def _effort_aware_order():
    """按 `risk_probability / sqrt(LA + LD + 1)` 降序。

    分母加 1 既避免除零，也让「没有改动行」的提交退化为按概率排序；
    LA / LD 取模型对应特征集的特征向量，缺少向量时 COALESCE 为 0。
    """
    effort = func.coalesce(FeatureVector.f5_la, 0) + func.coalesce(FeatureVector.f6_ld, 0) + 1.0
    return (Prediction.risk_probability / func.sqrt(effort)).desc()


def _apply_effort_join(stmt, feature_set: str | None):
    """effort_aware 排序需要 join 特征向量；按特征集过滤避免两类特征集各一行导致重复。"""
    return stmt.outerjoin(
        FeatureVector,
        (FeatureVector.commit_id == Commit.id)
        & (FeatureVector.feature_set == (feature_set or FeatureSet.KAMEI14.value)),
    )


class PredictionRepo(BaseRepo[Prediction]):
    """预测结果仓储。"""

    model = Prediction

    def get_by_commit_model(self, commit_id: int, model_run_id: int) -> Prediction | None:
        """按「提交 + 模型」取预测结果，即预测的幂等键。"""
        stmt = select(Prediction).where(
            Prediction.commit_id == commit_id,
            Prediction.model_run_id == model_run_id,
        )
        return self.session.scalar(stmt)

    def list_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Prediction]:
        """按缺陷概率降序返回某仓库的预测结果，可按模型过滤。"""
        stmt = (
            select(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id)
        )
        if model_run_id is not None:
            stmt = stmt.where(Prediction.model_run_id == model_run_id)
        stmt = stmt.order_by(Prediction.risk_probability.desc()).offset(offset).limit(limit)
        return list(self.session.scalars(stmt))

    def _filtered_stmt(self, repository_id: int, *, model_run_id: int, risk_level: str | None):
        """构造「某仓库 + 某模型」的过滤条件，可选按风险等级筛选。"""
        stmt = (
            select(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(
                Commit.repository_id == repository_id,
                Prediction.model_run_id == model_run_id,
            )
        )
        if risk_level is not None:
            stmt = stmt.where(Prediction.risk_level == risk_level)
        return stmt

    def count_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        risk_level: str | None = None,
    ) -> int:
        """统计某仓库在某模型下的预测条数，可按风险等级筛选（API-03 分页总数）。"""
        base = self._filtered_stmt(repository_id, model_run_id=model_run_id, risk_level=risk_level)
        stmt = select(func.count()).select_from(base.subquery())
        return int(self.session.scalar(stmt) or 0)

    def page_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        sort: str = "risk_desc",
        risk_level: str | None = None,
        offset: int = 0,
        limit: int = 20,
        feature_set: str | None = None,
    ) -> list[tuple[Prediction, Commit]]:
        """分页返回某仓库的预测及其提交，按 sort 排序（API-03）。

        `sort="effort_aware"` 时按「缺陷概率 / sqrt(改动行数 + 1)」排序，
        需要 `feature_set` 指定读取哪一类特征向量；其余排序忽略该参数。

        返回 (预测, 提交) 二元组，避免调用方二次查询。
        """
        effort_aware = sort == SORT_EFFORT_AWARE
        order = (
            _effort_aware_order()
            if effort_aware
            else _SORT_COLUMNS.get(sort, _SORT_COLUMNS["risk_desc"])
        )
        stmt = self._filtered_stmt(repository_id, model_run_id=model_run_id, risk_level=risk_level)
        if effort_aware:
            stmt = _apply_effort_join(stmt, feature_set)
        # 以 (主排序, 提交时间, id) 兜底，保证稳定顺序、分页不跳条。
        stmt = (
            stmt.add_columns(Commit)
            .order_by(order, Commit.committed_at.desc(), Prediction.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return [(row[0], row[1]) for row in self.session.execute(stmt).all()]

    def list_all_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        sort: str = "risk_desc",
        risk_level: str | None = None,
        feature_set: str | None = None,
    ) -> list[tuple[Prediction, Commit]]:
        """返回某仓库在某模型下的全部预测及其提交，供 CSV 导出使用。

        与 `page_by_repository` 共用筛选与排序语义，但不分页——导出的行集必须与
        列表在同一组筛选条件下完全一致，不能因为分页上限少给数据。
        """
        effort_aware = sort == SORT_EFFORT_AWARE
        order = (
            _effort_aware_order()
            if effort_aware
            else _SORT_COLUMNS.get(sort, _SORT_COLUMNS["risk_desc"])
        )
        stmt = self._filtered_stmt(repository_id, model_run_id=model_run_id, risk_level=risk_level)
        if effort_aware:
            stmt = _apply_effort_join(stmt, feature_set)
        stmt = stmt.add_columns(Commit).order_by(
            order, Commit.committed_at.desc(), Prediction.id.desc()
        )
        return [(row[0], row[1]) for row in self.session.execute(stmt).all()]

    def count_by_risk_level(
        self, repository_id: int, risk_level: str, *, model_run_id: int | None = None
    ) -> int:
        """统计某仓库指定风险等级的预测条数（API-02 的 high_risk_commits 用）。

        只统计有预测结果的提交；尚无预测时返回 0，不把「未预测」误算成低风险。
        `model_run_id` 用于把统计限定在**当前模型**上——否则历史模型的预测会一起被算进来。
        """
        stmt = (
            select(func.count())
            .select_from(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id, Prediction.risk_level == risk_level)
        )
        if model_run_id is not None:
            stmt = stmt.where(Prediction.model_run_id == model_run_id)
        return int(self.session.scalar(stmt) or 0)

    def existing_commit_ids(self, model_run_id: int, commit_ids: Sequence[int]) -> set[int]:
        """返回给定提交中「该模型已有预测结果」的提交 id 集合。

        供批量推理区分新增与覆盖：查询一次，避免逐条判断。
        """
        if not commit_ids:
            return set()
        stmt = select(Prediction.commit_id).where(
            Prediction.model_run_id == model_run_id,
            Prediction.commit_id.in_(commit_ids),
        )
        return set(self.session.scalars(stmt))

    def upsert(self, prediction: Prediction) -> Prediction:
        """按「提交 + 模型」幂等写入：重复预测更新既有结果，不产生重复行。"""
        existing = self.get_by_commit_model(prediction.commit_id, prediction.model_run_id)
        if existing is None:
            return self.add(prediction)
        self.merge_fields(existing, prediction, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
