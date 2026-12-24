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
from app.services.model_scope import SCOPE_DATASET, dataset_key_of, scope_of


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


def register_default_model(
    session: Session,
    candidates: Sequence[ModelRun],
) -> ActivationOutcome:
    """训练完成后给本批指定一个默认模型，让模型训完就能直接用。

    与 :func:`register_best_model` 的分工：

    - 这里**不比 AUC**——刚训练完还没有指标（指标要用户到评估页确认后才算）。
      所以它只是「默认」，不代表「最优」。
    - 只在**该作用域当前没有生效模型**时才登记，不覆盖用户正在用的那个。
      否则每训一次就换一次默认，用户刚选好的模型会被悄悄改掉。

    挑 id 最小的那个完成项：同一批模型是并行训出来的，先后没有优劣之分，
    取最小 id 只是为了结果确定、可复现，而不是在暗示它更好。
    """
    done = [model for model in candidates if model.status == "DONE"]
    if not done:
        return ActivationOutcome(activated=None, previous=None, changed=False)
    # 数据集模型没有「生效默认」概念：它们按数据集供用户显式挑选，
    # 不能登记到全局作用域（repository_id 同为 NULL）。
    if scope_of(done[0]) == SCOPE_DATASET:
        return ActivationOutcome(activated=None, previous=None, changed=False)

    repo = ModelRunRepo(session)
    # 同作用域判断：仓库模型不能把全局模型的默认位顶掉，反之亦然
    scope_id = done[0].repository_id
    active = repo.get_active_for_repository(
        scope_id, owner_id=done[0].owner_id if scope_id is None else None
    )
    if active is not None:
        return ActivationOutcome(activated=active, previous=None, changed=False)

    first = min(done, key=lambda model: model.id)
    repo.activate(first)
    session.commit()
    return ActivationOutcome(activated=first, previous=None, changed=True)


def register_best_model(
    session: Session,
    candidates: Sequence[ModelRun],
) -> ActivationOutcome:
    """从本批训练结果中登记最优模型（任务 5.5）。

    `candidates` 应为本轮训练产出的全部 ``model_run`` 记录。无论是否发生替换，
    本批记录本身都已在库中留存，供横向对比与审计。

    评估完成后调用：此时候选都有 AUC，才谈得上「谁最优」。
    """
    repo = ModelRunRepo(session)
    if not candidates:
        return ActivationOutcome(activated=None, previous=None, changed=False)
    if scope_of(candidates[0]) == SCOPE_DATASET:
        # 数据集模型的 repository_id 也为 NULL，若按字段比较会误入全局作用域并
        # 顶替全局兜底模型；数据集间也不应互相激活，返回不变即可。
        return ActivationOutcome(activated=None, previous=None, changed=False)
    # 只在同一作用域内比较：仓库模型与全局模型互不覆盖，否则一个仓库训练出
    # 低 AUC 模型也会被别处的生效模型挡住（或反过来把别人顶掉）
    scope_id = candidates[0].repository_id
    first_scope = scope_of(candidates[0])
    first_owner = candidates[0].owner_id
    active = repo.get_active_for_repository(
        scope_id, owner_id=first_owner if scope_id is None else None
    )
    # 数据集模型与全局模型共用 repository_id=NULL，候选里混入时必须排除；
    # 全局模型还按所有者隔离，不能拿别的账号的模型来比 AUC。
    first_key = dataset_key_of(candidates[0])
    scoped = [
        model
        for model in candidates
        if scope_of(model) == first_scope
        and (first_scope != SCOPE_DATASET or dataset_key_of(model) == first_key)
        and (scope_id is not None or model.owner_id == first_owner)
    ]
    best = _best_by_auc(scoped)

    if best is None:
        # 本批没有任何可比较的 AUC：不改变现状
        return ActivationOutcome(activated=active, previous=None, changed=False)

    if active is None:
        repo.activate(best)
        session.commit()
        return ActivationOutcome(activated=best, previous=None, changed=True)

    # 生效模型缺失 AUC 时无法比较，按「新模型更优」处理，避免模型永远无法替换。
    # 这条也覆盖「训练时先登记的默认模型」：它当时没有指标，评估后应当被
    # 真正算出的最优项替换掉。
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
