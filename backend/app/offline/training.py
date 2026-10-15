"""训练流水线：在给定样本上训练全部已注册模型，并隔离单个模型的失败。

对应 OpenSpec 变更 `add-model-suite` 任务 5.6——

> 实现单个模型训练失败的隔离，验证：单测模拟一个模型抛异常后其余模型仍完成训练

单个模型（尤其是深度学习模型）在小样本上可能不收敛或抛异常；一个模型失败不应
导致整批训练白跑，因此流水线收集每个模型的结果与错误原因，而不是抛出中断。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.offline.models import DefectModel, Features, Labels, ModelRegistry, default_registry


class TrainingStatus(StrEnum):
    """单个模型的训练结果状态。"""

    OK = "ok"
    FAILED = "failed"


@dataclass(frozen=True)
class TrainingOutcome:
    """单个模型的训练结果。"""

    model_type: str
    status: TrainingStatus
    error: str | None = None
    """失败原因（``类型名: 说明``）；成功时为 None。"""

    @property
    def succeeded(self) -> bool:
        """该模型是否训练成功。"""
        return self.status is TrainingStatus.OK


@dataclass(frozen=True)
class TrainingReport:
    """一次批量训练的结果汇总。"""

    models: dict[str, DefectModel]
    """训练成功的模型：类型标识 → 已训练实例。"""

    outcomes: tuple[TrainingOutcome, ...]
    """全部模型的训练结果，按类型标识字典序。"""

    @property
    def succeeded_types(self) -> list[str]:
        """训练成功的类型标识。"""
        return [outcome.model_type for outcome in self.outcomes if outcome.succeeded]

    @property
    def failed_types(self) -> list[str]:
        """训练失败的类型标识。"""
        return [outcome.model_type for outcome in self.outcomes if not outcome.succeeded]

    def error_of(self, model_type: str) -> str | None:
        """返回某类型的失败原因；该模型成功时返回 None。"""
        for outcome in self.outcomes:
            if outcome.model_type == model_type:
                return outcome.error
        return None


def train_all(
    features: Features,
    labels: Labels,
    *,
    registry: ModelRegistry | None = None,
) -> TrainingReport:
    """训练注册表中的全部模型，返回成功模型与逐模型的训练结果。

    未显式提供注册表时使用 :func:`app.offline.models.default_registry`
    （经典机器学习 4 种 + 深度学习 4 种）。
    """
    active = registry if registry is not None else default_registry()
    models: dict[str, DefectModel] = {}
    outcomes: list[TrainingOutcome] = []

    for model_type in active.types():
        try:
            model = active.create(model_type)
            model.fit(features, labels)
        # 隔离任意模型实现抛出的异常，单个模型失败不中断其余模型（任务 5.6）
        except Exception as exc:  # noqa: BLE001
            outcomes.append(
                TrainingOutcome(
                    model_type=model_type,
                    status=TrainingStatus.FAILED,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
            continue
        models[model_type] = model
        outcomes.append(TrainingOutcome(model_type=model_type, status=TrainingStatus.OK))

    return TrainingReport(models=models, outcomes=tuple(outcomes))
