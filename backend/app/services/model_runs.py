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
    # 只在同一作用域内比较：仓库模型与全局模型互不覆盖，否则一个仓库训练出
    # 低 AUC 模型也会被别处的生效模型挡住（或反过来把别人顶掉）
    scope_id = candidates[0].repository_id if candidates else None
    active = repo.get_active_for_repository(scope_id)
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


def list_model_evaluations(session: Session) -> list[ModelRun]:
    """按 AUC 降序返回全部模型评估记录（任务 5.7）。

    规格要求空库时返回空列表与总数 0、不报错，因此这里不做「至少一条」校验。
    """
    return ModelRunRepo(session).list_by_auc()
