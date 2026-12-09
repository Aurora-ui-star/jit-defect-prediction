"""预测行保留策略：同一仓库只保留最近一次预测所用的模型。

风险页、趋势、分布、导出都是「按当前审查模型看一份结果」，历史模型的预测行留着
既不会被读到，又会随模型数量线性膨胀。这里按仓库裁剪：只保留最近一次预测所用
模型的预测行，其余删除。
"""

from __future__ import annotations

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.prediction import Prediction


def latest_prediction_model(session: Session, repository_id: int) -> int | None:
    """返回该仓库最近一次预测所用的模型 id；没有预测时返回 None。"""
    return session.scalar(
        select(Prediction.model_run_id)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository_id)
        .order_by(Prediction.predicted_at.desc(), Prediction.id.desc())
        .limit(1)
    )


def prune_superseded_predictions(session: Session, repository_id: int) -> int:
    """删除该仓库中非「最新一次预测模型」的预测行，返回删除条数。

    调用方负责提交事务：预测写入与裁剪在同一事务里，避免中途失败留下半截数据。
    """
    keep = latest_prediction_model(session, repository_id)
    if keep is None:
        return 0

    stale_ids = list(
        session.scalars(
            select(Prediction.id)
            .join(Commit, Commit.id == Prediction.commit_id)
            .where(Commit.repository_id == repository_id)
            .where(Prediction.model_run_id != keep)
        )
    )
    if not stale_ids:
        return 0

    session.execute(sql_delete(Prediction).where(Prediction.id.in_(stale_ids)))
    return len(stale_ids)


def prune_for_commits(session: Session, commit_ids: list[int]) -> int:
    """按一批提交反查所属仓库，逐个仓库裁剪；用于预测写入后的收尾。"""
    if not commit_ids:
        return 0
    repository_ids = set(
        session.scalars(select(Commit.repository_id).where(Commit.id.in_(commit_ids)).distinct())
    )
    return sum(
        prune_superseded_predictions(session, repository_id) for repository_id in repository_ids
    )


__all__ = ["latest_prediction_model", "prune_for_commits", "prune_superseded_predictions"]
