"""算法清单（B10）。

训练页需要按算法动态生成「勾选 + 参数输入」表单，因此后端把 8 种模型的显示名、
类别、可调参数与简介集中在这里返回。

**参数定义的唯一来源是** :data:`app.offline.hyperparams.SPECS`：训练流水线用它校验
用户提交的超参（C1），这里只负责把它展示出去。两处共用一份定义，才不会出现
「表单上能填 100、模型里其实写死 200」的漂移。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models.model_run import ModelType
from app.offline.hyperparams import HyperparamSpec, specs_for

AlgorithmParam = HyperparamSpec
"""参数定义与训练侧校验共用同一个类型，避免两份字段各说各话。"""


@dataclass(frozen=True)
class AlgorithmInfo:
    """一种算法及其可调参数。"""

    key: str
    name: str
    category: str
    description: str
    params: tuple[AlgorithmParam, ...] = field(default_factory=tuple)


ALGORITHMS: tuple[AlgorithmInfo, ...] = (
    AlgorithmInfo(
        key=ModelType.LOGISTIC.value,
        name="逻辑回归",
        category="classic",
        description="线性基线，可解释性强，适合小样本与快速对比。",
        params=specs_for(ModelType.LOGISTIC.value),
    ),
    AlgorithmInfo(
        key=ModelType.RANDOM_FOREST.value,
        name="随机森林",
        category="classic",
        description="集成树模型，对特征缩放不敏感，表格数据上通常最稳。",
        params=specs_for(ModelType.RANDOM_FOREST.value),
    ),
    AlgorithmInfo(
        key=ModelType.XGBOOST.value,
        name="XGBoost",
        category="classic",
        description="梯度提升树，精度高，训练成本高于随机森林。",
        params=specs_for(ModelType.XGBOOST.value),
    ),
    AlgorithmInfo(
        key=ModelType.NAIVE_BAYES.value,
        name="朴素贝叶斯",
        category="classic",
        description="概率基线，训练极快，可与其余模型形成速度对照。",
        params=specs_for(ModelType.NAIVE_BAYES.value),
    ),
    AlgorithmInfo(
        key=ModelType.DNN.value,
        name="DNN",
        category="deep",
        description="多层感知机，捕捉特征间的非线性组合。",
        params=specs_for(ModelType.DNN.value),
    ),
    AlgorithmInfo(
        key=ModelType.LSTM.value,
        name="LSTM",
        category="deep",
        description="循环网络，用于建模特征序列上的依赖。",
        params=specs_for(ModelType.LSTM.value),
    ),
    AlgorithmInfo(
        key=ModelType.CNN.value,
        name="CNN",
        category="deep",
        description="卷积网络，用于局部特征组合。",
        params=specs_for(ModelType.CNN.value),
    ),
    AlgorithmInfo(
        key=ModelType.TRANSFORMER.value,
        name="Transformer",
        category="deep",
        description="自注意力网络，作为深度模型的上限对照。",
        params=specs_for(ModelType.TRANSFORMER.value),
    ),
)


def list_algorithms() -> list[AlgorithmInfo]:
    """按固定顺序返回 8 种算法。"""
    return list(ALGORITHMS)


__all__ = ["ALGORITHMS", "AlgorithmInfo", "AlgorithmParam", "list_algorithms"]
