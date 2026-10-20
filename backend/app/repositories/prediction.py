"""prediction 表的数据访问。唯一键为 (commit_id, model_run_id)。"""

from __future__ import annotations

from sqlalchemy import func, select

from app.models.commit import Commit
from app.models.prediction import Prediction
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = ("risk_probability", "risk_level", "top_factors")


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

    def count_by_risk_level(self, repository_id: int, risk_level: str) -> int:
        """统计某仓库指定风险等级的预测条数（API-02 的 high_risk_commits 用）。

        只统计有预测结果的提交；尚无预测时返回 0，不把「未预测」误算成低风险。
        """
        stmt = (
            select(func.count())
            .select_from(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id, Prediction.risk_level == risk_level)
        )
        return int(self.session.scalar(stmt) or 0)

    def upsert(self, prediction: Prediction) -> Prediction:
        """按「提交 + 模型」幂等写入：重复预测更新既有结果，不产生重复行。"""
        existing = self.get_by_commit_model(prediction.commit_id, prediction.model_run_id)
        if existing is None:
            return self.add(prediction)
        self.merge_fields(existing, prediction, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
