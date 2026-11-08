"""算法清单（B10）。

训练页需要按算法动态生成「勾选 + 参数输入」表单，因此后端把 8 种模型的显示名、
类别、可调参数与简介集中在这里返回。参数默认值与范围只描述「训练页可填什么」，
具体训练实现由 A1 / C1 消费。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models.model_run import ModelType


@dataclass(frozen=True)
class AlgorithmParam:
    """一个可调参数。"""

    name: str
    type: str
    default: float | int
    minimum: float | int
    maximum: float | int


@dataclass(frozen=True)
class AlgorithmInfo:
    """一种算法及其可调参数。"""

    key: str
    name: str
    category: str
    description: str
    params: tuple[AlgorithmParam, ...] = field(default_factory=tuple)


def _deep_params() -> tuple[AlgorithmParam, ...]:
    return (
        AlgorithmParam("epochs", "int", 20, 1, 200),
        AlgorithmParam("learning_rate", "float", 0.001, 0.00001, 0.1),
        AlgorithmParam("hidden", "int", 64, 8, 512),
    )


ALGORITHMS: tuple[AlgorithmInfo, ...] = (
    AlgorithmInfo(
        key=ModelType.LOGISTIC.value,
        name="逻辑回归",
        category="classic",
        description="线性基线，可解释性强，适合小样本与快速对比。",
        params=(AlgorithmParam("C", "float", 1.0, 0.01, 100.0),),
    ),
    AlgorithmInfo(
        key=ModelType.RANDOM_FOREST.value,
        name="随机森林",
        category="classic",
        description="集成树模型，对特征缩放不敏感，表格数据上通常最稳。",
        params=(AlgorithmParam("n_estimators", "int", 100, 10, 500),),
    ),
    AlgorithmInfo(
        key=ModelType.XGBOOST.value,
        name="XGBoost",
        category="classic",
        description="梯度提升树，精度高，训练成本高于随机森林。",
        params=(
            AlgorithmParam("n_estimators", "int", 100, 10, 500),
            AlgorithmParam("max_depth", "int", 6, 2, 20),
            AlgorithmParam("learning_rate", "float", 0.1, 0.001, 1.0),
        ),
    ),
    AlgorithmInfo(
        key=ModelType.NAIVE_BAYES.value,
        name="朴素贝叶斯",
        category="classic",
        description="概率基线，训练极快，可与其余模型形成速度对照。",
        params=(AlgorithmParam("var_smoothing", "float", 1e-09, 1e-12, 1e-01),),
    ),
    AlgorithmInfo(
        key=ModelType.DNN.value,
        name="DNN",
        category="deep",
        description="多层感知机，捕捉特征间的非线性组合。",
        params=_deep_params(),
    ),
    AlgorithmInfo(
        key=ModelType.LSTM.value,
        name="LSTM",
        category="deep",
        description="循环网络，用于建模特征序列上的依赖。",
        params=_deep_params(),
    ),
    AlgorithmInfo(
        key=ModelType.CNN.value,
        name="CNN",
        category="deep",
        description="卷积网络，用于局部特征组合。",
        params=_deep_params(),
    ),
    AlgorithmInfo(
        key=ModelType.TRANSFORMER.value,
        name="Transformer",
        category="deep",
        description="自注意力网络，作为深度模型的上限对照。",
        params=_deep_params(),
    ),
)


def list_algorithms() -> list[AlgorithmInfo]:
    """按固定顺序返回 8 种算法。"""
    return list(ALGORITHMS)


__all__ = ["ALGORITHMS", "AlgorithmInfo", "AlgorithmParam", "list_algorithms"]
