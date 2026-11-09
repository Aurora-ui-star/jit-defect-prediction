"""模型超参数：可调参数的定义、默认值与校验（任务 C1）。

同一份定义供两处使用，避免「表单上能填 100、模型里其实写死 200」的漂移：

- :mod:`app.services.algorithms` 用它生成 ``GET /algorithms`` 的参数元数据（B10 / C7）；
- 训练流水线用它校验用户传入的 ``hyperparams``，补齐默认值后再交给模型实现。

**默认值一律取各模型实现原有的常量**，因此不传超参时训练行为与引入本模块前完全一致；
调用方只覆盖自己关心的项，其余自动回落到默认值。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.models.model_run import ModelType
from app.offline.deep_models import DNN_HIDDEN, EPOCHS, HIDDEN, LEARNING_RATE

Hyperparams = dict[str, float | int]
"""一份已解析的超参：参数名 → 取值。"""


@dataclass(frozen=True)
class HyperparamSpec:
    """一个可调参数的定义。

    ``type`` 取 ``int`` 或 ``float``；``minimum`` / ``maximum`` 为闭区间边界。
    """

    name: str
    type: str
    default: float | int
    minimum: float | int
    maximum: float | int


class InvalidHyperparameterError(ValueError):
    """参数名未知、类型不符或取值越界。"""


# 深度模型共用的训练参数；默认值直接取实现里的常量，避免两处各写一份而漂移。
_DEEP_EPOCHS = EPOCHS
"""训练轮数默认值，来自 ``deep_models.EPOCHS``。"""

_DEEP_LEARNING_RATE = LEARNING_RATE
"""Adam 学习率默认值，来自 ``deep_models.LEARNING_RATE``。"""


def _deep_specs(hidden_default: int) -> tuple[HyperparamSpec, ...]:
    """四种深度模型共用的三个参数；只有 ``hidden`` 的默认值随模型不同。"""
    return (
        HyperparamSpec("epochs", "int", _DEEP_EPOCHS, 1, 200),
        HyperparamSpec("learning_rate", "float", _DEEP_LEARNING_RATE, 0.00001, 0.1),
        HyperparamSpec("hidden", "int", hidden_default, 8, 512),
    )


SPECS: dict[str, tuple[HyperparamSpec, ...]] = {
    ModelType.LOGISTIC.value: (
        # 正则化强度的倒数，sklearn 默认 1.0
        HyperparamSpec("C", "float", 1.0, 0.01, 100.0),
    ),
    ModelType.RANDOM_FOREST.value: (
        # 与 classic_models.N_ESTIMATORS 一致
        HyperparamSpec("n_estimators", "int", 200, 10, 500),
    ),
    ModelType.XGBOOST.value: (
        HyperparamSpec("n_estimators", "int", 200, 10, 500),
        # 三者均为 XGBoost 自身的默认值，保证不传参时行为不变
        HyperparamSpec("max_depth", "int", 6, 2, 20),
        HyperparamSpec("learning_rate", "float", 0.3, 0.001, 1.0),
    ),
    # GaussianNB 的可调项是方差平滑，不是 MultinomialNB 的 alpha
    ModelType.NAIVE_BAYES.value: (HyperparamSpec("var_smoothing", "float", 1e-9, 1e-12, 0.1),),
    # 隐层默认值直接取实现里的常量，避免「表单默认 64、模型实际 16」的漂移
    ModelType.DNN.value: _deep_specs(hidden_default=DNN_HIDDEN),
    ModelType.LSTM.value: _deep_specs(hidden_default=HIDDEN),
    ModelType.CNN.value: _deep_specs(hidden_default=HIDDEN),
    ModelType.TRANSFORMER.value: _deep_specs(hidden_default=HIDDEN),
}
"""模型类型 → 可调参数定义；顺序即表单展示顺序。"""


def specs_for(model_type: str) -> tuple[HyperparamSpec, ...]:
    """返回某个模型的可调参数定义；未登记的模型返回空元组（不是错误）。

    未登记的模型意味着「尚无实现」，`GET /algorithms` 仍应把它列出来，
    参数列表为空即可——这与「参数名非法」是两回事。
    """
    return SPECS.get(model_type, ())


def _coerce(spec: HyperparamSpec, value: Any) -> float | int:
    """把单个取值校验并转换成目标类型；不合法时抛 :class:`InvalidHyperparameterError`。"""
    # bool 是 int 的子类，必须单独排除，否则 True 会被当成 1
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidHyperparameterError(f"参数 {spec.name} 需为数值，收到 {value!r}")

    if spec.type == "int":
        if isinstance(value, float) and not value.is_integer():
            raise InvalidHyperparameterError(f"参数 {spec.name} 需为整数，收到 {value!r}")
        value = int(value)

    if not spec.minimum <= value <= spec.maximum:
        raise InvalidHyperparameterError(
            f"参数 {spec.name} 需在 {spec.minimum}~{spec.maximum} 之间，收到 {value!r}"
        )
    return value


def resolve(model_type: str, params: Mapping[str, Any] | None = None) -> Hyperparams:
    """校验用户传入的超参并补齐默认值。

    ``params`` 为 None 时返回全部默认值——不传超参与引入本模块前行为一致。
    参数名未知、类型不符或越界时抛 :class:`InvalidHyperparameterError`，
    由调用方翻译成 ``TRAIN_CONFIG_INVALID``（不静默忽略，避免拼写错误被吞掉）。
    """
    specs = specs_for(model_type)
    resolved: Hyperparams = {spec.name: spec.default for spec in specs}
    if not params:
        return resolved

    known = {spec.name for spec in specs}
    unknown = sorted(key for key in params if key not in known)
    if unknown:
        allowed = "、".join(sorted(known)) or "无"
        raise InvalidHyperparameterError(
            f"模型 {model_type} 不支持的参数：{'、'.join(unknown)}（可选：{allowed}）"
        )

    for spec in specs:
        if spec.name in params:
            resolved[spec.name] = _coerce(spec, params[spec.name])
    return resolved


__all__ = [
    "SPECS",
    "HyperparamSpec",
    "Hyperparams",
    "InvalidHyperparameterError",
    "resolve",
    "specs_for",
]
