"""训练流水线：把样本集转成模型输入，训练全部已注册模型，并隔离单个模型的失败。

对应 OpenSpec 变更 `add-model-suite` 任务 5.6——

> 实现单个模型训练失败的隔离，验证：单测模拟一个模型抛异常后其余模型仍完成训练

单个模型（尤其是深度学习模型）在小样本上可能不收敛或抛异常；一个模型失败不应
导致整批训练白跑，因此流水线收集每个模型的结果与错误原因，而不是抛出中断。

本模块同时承担**样本层与模型层的衔接**：`add-szz-labeling` 产出的
:class:`~app.offline.samples.Sample` 承载的是按 Kamei 度量元命名的特征字典，
而模型接口要的是定序的数值矩阵，两者由 :func:`training_data_from_samples` 转换。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.offline.features import ALL_FEATURES
from app.offline.models import DefectModel, Features, Labels, ModelRegistry, default_registry
from app.offline.samples import Sample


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


@dataclass(frozen=True)
class TrainingData:
    """模型输入：定序的特征矩阵、标签，以及与每行对应的提交哈希。"""

    features: list[list[float]]
    labels: list[int]
    commit_hashes: list[str]
    """与 features / labels 逐行对应；评估指标与回写预测结果时据此回溯到提交。"""

    def __len__(self) -> int:
        """样本条数。"""
        return len(self.labels)


def training_data_from_samples(
    samples: Sequence[Sample],
    *,
    feature_names: Sequence[str] = ALL_FEATURES,
) -> TrainingData:
    """把样本集转换为模型输入矩阵。

    **列序由 `feature_names` 决定，而不是特征字典的插入顺序。** 这是必须的：若按
    字典自身的键序取值，列的含义会随键首次出现的次序漂移，模型仍能训练、指标也看似
    正常，但「第 3 列是 NF」这类前提已不再成立——属于不会报错的静默劣化。默认列序取
    Kamei 14 维（``ALL_FEATURES``），与 ``feature_vector`` 表的 ``f1_..f14_`` 列序一致。

    任一特征缺失时直接报错而不是补 0：缺失通常意味着上游特征计算没有覆盖该提交，
    用 0 填补会把问题埋进训练集，交给调用方显式处理更安全。
    """
    rows: list[list[float]] = []
    labels: list[int] = []
    commit_hashes: list[str] = []

    for sample in samples:
        missing = [name for name in feature_names if name not in sample.features]
        if missing:
            raise ValueError(f"样本 {sample.commit_hash[:8]} 缺少特征：{'、'.join(missing)}")
        rows.append([float(sample.features[name]) for name in feature_names])
        labels.append(int(sample.label))
        commit_hashes.append(sample.commit_hash)

    return TrainingData(features=rows, labels=labels, commit_hashes=commit_hashes)


def train_samples(
    samples: Sequence[Sample],
    *,
    registry: ModelRegistry | None = None,
    feature_names: Sequence[str] = ALL_FEATURES,
    hyperparams: Mapping[str, Mapping[str, Any]] | None = None,
) -> TrainingReport:
    """在样本集上训练全部已注册模型：组装矩阵 + 训练。"""
    data = training_data_from_samples(samples, feature_names=feature_names)
    return train_all(data.features, data.labels, registry=registry, hyperparams=hyperparams)


def train_all(
    features: Features,
    labels: Labels,
    *,
    registry: ModelRegistry | None = None,
    history: Features | None = None,
    hyperparams: Mapping[str, Mapping[str, Any]] | None = None,
    on_epoch: Callable[[str, int, float | None, float | None], None] | None = None,
) -> TrainingReport:
    """训练注册表中的全部模型，返回成功模型与逐模型的训练结果。

    未显式提供注册表时使用 :func:`app.offline.models.default_registry`
    （经典机器学习 4 种 + 深度学习 4 种）。

    ``hyperparams`` 按模型类型给出参数，例如 ``{"random_forest": {"n_estimators": 50}}``；
    未列出的模型取默认值。参数非法时该模型记为失败，其余模型照常训练——
    与单个模型训练失败隔离的口径一致。
    """
    active = registry if registry is not None else default_registry()
    per_type = hyperparams or {}
    models: dict[str, DefectModel] = {}
    outcomes: list[TrainingOutcome] = []

    for model_type in active.types():
        try:
            model = active.create(model_type, per_type.get(model_type))
            epoch_cb = (
                (lambda epoch, loss, auc, mt=model_type: on_epoch(mt, epoch, loss, auc))
                if on_epoch
                else None
            )
            model.fit(features, labels, history=history, on_epoch=epoch_cb)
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
