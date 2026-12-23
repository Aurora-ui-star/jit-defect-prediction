"""模型保留策略：模型列表不能随训练次数无限增长。

每个「账号 + 作用域（仓库 / 全局 / 数据集）+ 算法 + 特征集」只保留三份：
模型按所有者隔离，不能因为一个账号训练得多就把别的账号的模型清掉。

1. 当前默认模型（``is_active``），用户手动指定的优先；
2. 最近一批里 AUC 最高的（通常是新的候选）；
3. 历史 AUC 最高的（老基线，便于回归对比）。

其余记录标记软删除（``deleted_at``）并连同 ``.pkl`` 产物一起清理；预测记录先显式
删除，因为 SQLite 默认不启用外键级联，留着会变成孤儿行。
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.services.model_management import models_dir
from app.services.model_scope import dataset_key_of, scope_of

#: 每个分组保留的模型数量
KEEP_PER_GROUP = 3


def _group_key(model: ModelRun) -> tuple:
    """同一分组内的模型互为替代品，组外互不影响。"""
    return (
        model.owner_id,
        scope_of(model),
        model.repository_id,
        dataset_key_of(model),
        model.model_type,
        model.feature_set,
    )


def _discard(session: Session, model: ModelRun) -> Path:
    """标记删除模型记录，返回待清理的产物路径。

    文件删除放到事务提交之后：否则数据库回滚了、文件却已经没了，模型变成半残。
    """
    session.execute(sql_delete(Prediction).where(Prediction.model_run_id == model.id))
    model.is_active = False
    model.deleted_at = datetime.now(UTC).replace(tzinfo=None)
    return models_dir() / f"{model.id}.pkl"


def _latest_batch(group: list[ModelRun]) -> str | None:
    batches: dict[str, datetime] = {}
    for model in group:
        if not model.batch_id:
            continue
        stamp = model.trained_at or datetime.min
        if stamp > batches.get(model.batch_id, datetime.min):
            batches[model.batch_id] = stamp
    if not batches:
        return None
    return max(batches, key=lambda key: batches[key])


def prune_models(session: Session, *, keep: int = KEEP_PER_GROUP) -> int:
    """按保留策略清理模型与产物，返回删除的模型数量。"""
    groups: dict[tuple, list[ModelRun]] = defaultdict(list)
    alive = select(ModelRun).where(ModelRun.deleted_at.is_(None)).order_by(ModelRun.id)
    for model in session.scalars(alive):
        groups[_group_key(model)].append(model)

    removed = 0
    artifacts: list[Path] = []
    for group in groups.values():
        if len(group) <= keep:
            continue
        keepers: dict[int, ModelRun] = {}
        active = next((model for model in group if model.is_active), None)
        if active is not None:
            keepers[active.id] = active
        latest = _latest_batch(group)
        if latest is not None:
            candidates = [model for model in group if model.batch_id == latest]
            best_latest = max(candidates, key=lambda model: model.auc or 0.0)
            keepers[best_latest.id] = best_latest
        best_overall = max(group, key=lambda model: model.auc or 0.0)
        keepers[best_overall.id] = best_overall

        for model in group:
            if model.id in keepers:
                continue
            artifacts.append(_discard(session, model))
            removed += 1

    if removed:
        session.commit()
        # 先提交、再删文件：即便删文件失败，也只是留下孤儿文件，不影响数据一致性
        for path in artifacts:
            try:
                path.unlink(missing_ok=True)
            except OSError:  # noqa: PERF203 - 单个文件删不掉不影响其它模型
                continue
    return removed


__all__ = ["KEEP_PER_GROUP", "prune_models"]
