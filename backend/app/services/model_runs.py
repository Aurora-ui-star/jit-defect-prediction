"""模型训练记录的服务编排：最优模型登记与生效（任务 5.5）。

规则见 OpenSpec `model-training`「最优模型登记与生效」：

- 尚无生效模型 → 取本批 AUC 最高的模型登记为生效；
- 新模型 AUC **高于**当前生效模型 → 替换，原生效模型置为非生效；
- 新模型 AUC **不高于**当前生效模型 → 保持原生效模型不变，仅保留本次模型记录。

「当前生效模型」由 ``model_run.is_active`` 标识，系统中至多一条。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.repositories import ModelRunRepo


@dataclass(frozen=True)
class ActivationOutcome:
    """一次「最优模型登记」的结果。"""

    activated: ModelRun | None
    """登记完成后生效的模型；本批无可比较 AUC 且此前也无生效模型时为 None。"""

    previous: ModelRun | None
    """被替换掉的原生效模型；未发生替换时为 None。"""

    changed: bool
    """本次调用是否改变了生效模型。"""


def _best_by_auc(candidates: Sequence[ModelRun]) -> ModelRun | None:
    """取 AUC 最高的候选；并列时取 id 较小者，保证结果确定、可复现。"""
    scored = [model for model in candidates if model.auc is not None]
    if not scored:
        return None
    ordered = sorted(scored, key=lambda model: model.id)
    return max(ordered, key=lambda model: model.auc)  # type: ignore[arg-type,return-value]


def register_best_model(
    session: Session,
    candidates: Sequence[ModelRun],
) -> ActivationOutcome:
    """从本批训练结果中登记最优模型（任务 5.5）。

    `candidates` 应为本轮训练产出的全部 ``model_run`` 记录。无论是否发生替换，
    本批记录本身都已在库中留存，供横向对比与审计。
    """
    repo = ModelRunRepo(session)
    active = repo.get_active()
    best = _best_by_auc(candidates)

    if best is None:
        # 本批没有任何可比较的 AUC：不改变现状
        return ActivationOutcome(activated=active, previous=None, changed=False)

    if active is None:
        repo.activate(best)
        session.commit()
        return ActivationOutcome(activated=best, previous=None, changed=True)

    # 生效模型缺失 AUC 时无法比较，按「新模型更优」处理，避免模型永远无法替换
    if active.auc is None or best.auc > active.auc:  # type: ignore[operator]
        repo.activate(best)
        session.commit()
        return ActivationOutcome(activated=best, previous=active, changed=True)

    return ActivationOutcome(activated=active, previous=None, changed=False)


@dataclass(frozen=True)
class ModelEvaluation:
    """一个模型记录及其全部评估指标（API-06 列表项）。"""

    id: int
    name: str
    model_type: str
    feature_set: str
    trained_at: datetime
    auc: float | None
    f1: float | None
    precision: float | None
    mcc: float | None
    recall_at_20pct_loc: float | None
    popt: float | None
    is_active: bool


def list_model_evaluations(session: Session) -> list[ModelEvaluation]:
    """返回全部模型记录及其评估指标，按 AUC 降序（任务 5.7）。

    无任何模型记录时返回空列表，由接口层转成「总数 0、空列表」，不报错。
    缺少 AUC 的记录排在末尾——它们尚未完成评估，不应压过有指标的结果。
    """
    return [
        ModelEvaluation(
            id=model.id,
            name=model.name,
            model_type=model.model_type,
            feature_set=model.feature_set,
            trained_at=model.trained_at,
            auc=model.auc,
            f1=model.f1,
            precision=model.precision,
            mcc=model.mcc,
            recall_at_20pct_loc=model.recall_at_20pct_loc,
            popt=model.popt,
            is_active=model.is_active,
        )
        for model in ModelRunRepo(session).list_by_auc()
    ]
