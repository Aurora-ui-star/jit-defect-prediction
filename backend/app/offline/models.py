"""缺陷预测模型的统一接口与注册表。

设计依据见《产品设计文档》v0.3「1.7 工程化与插件化」与 OpenSpec 变更
`add-model-suite` 的 design.md **D12**：新增预测模型只需实现统一的
``fit`` / ``predict_proba`` / ``explain`` 接口并注册到 :class:`ModelRegistry`，
训练与评估流水线无需改动——这是「≥2 类、不少于 8 种模型」可持续扩充的基础。

:meth:`DefectModel.explain` 的契约与实现由变更 `add-risk-explanation` 引入
（对应任务 6.2），此处只固定接口形状。

**依赖策略**：本模块与各实现类都不在导入期依赖 numpy / scikit-learn / torch，
而是在训练与预测的调用点按需导入（见 :func:`require`）。这样即使运行环境只装了
``.[dev]``（CI 即如此），整个离线层仍可被导入与静态检查。
"""

from __future__ import annotations

import importlib
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from types import ModuleType
from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:  # pragma: no cover - 仅供类型检查
    from app.offline.hyperparams import Hyperparams

Features = Sequence[Sequence[float]]
Labels = Sequence[int]
Contribution = dict[str, Any]
EpochCallback = Callable[[int, float | None, float | None], None]
"""逐轮回调：参数为（轮次, 训练损失, 验证 AUC）；无验证集时 AUC 为 None。"""


def require(module: str) -> ModuleType:
    """按需导入可选依赖；缺失时给出可操作的提示。"""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise RuntimeError(
            f'缺少可选依赖 `{module}`；请先安装机器学习依赖：pip install -e ".[ml]"'
        ) from exc


def as_features(features: Features) -> Any:
    """把特征序列转成二维浮点数组。"""
    return require("numpy").asarray(features, dtype=float)


def as_labels(labels: Labels) -> Any:
    """把标签序列转成一维整型数组。"""
    return require("numpy").asarray(labels, dtype=int)


class DefectModel(ABC):
    """缺陷预测模型的统一接口（design D12）。

    子类只需声明 :attr:`name` 与 :attr:`category`，并实现 ``fit`` / ``predict_proba``；
    注册到 :class:`ModelRegistry` 后即可被训练流水线统一调度。
    """

    name: ClassVar[str] = ""
    """模型类型标识，取值与 ``model_run.model_type`` 一致。"""

    category: ClassVar[str] = ""
    """模型类别：``classic``（经典机器学习）或 ``deep``（深度学习）。"""

    def __init__(self, hyperparams: Hyperparams | None = None) -> None:
        """``hyperparams`` 由 :func:`app.offline.hyperparams.resolve` 校验并补齐默认值。

        允许为 None：旧产物反序列化与既有测试都直接构造实例，此时各实现回落到自身常量。
        """
        self.hyperparams: Hyperparams = dict(hyperparams or {})

    @abstractmethod
    def fit(
        self,
        features: Features,
        labels: Labels,
        *,
        history: Features | None = None,
        on_epoch: EpochCallback | None = None,
    ) -> None:
        """在给定特征与缺陷标签上训练模型。

        ``history`` 为可选的时序上下文（每个样本前 K 个提交的专家特征拼成一行），
        只有序列模型会使用；其余模型应声明该参数并忽略（见 add-commit-history-context）。
        """

    @abstractmethod
    def predict_proba(
        self,
        features: Features,
        *,
        history: Features | None = None,
    ) -> list[float]:
        """返回每条样本的缺陷概率，取值于 [0, 1]。"""

    def explain(self, features: Features) -> list[Contribution]:
        """返回每条样本的特征贡献度（SHAP 归因），按贡献度降序。

        契约与实现由变更 `add-risk-explanation` 引入（任务 6.2）。
        """
        raise NotImplementedError("特征归因由 add-risk-explanation 变更引入（任务 6.2）")

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name} category={self.category}>"


class ModelRegistry:
    """模型类型注册表：把类型标识映射到可构造的模型类（design D12）。

    注意与「当前生效模型」区分：后者是 ``model_run.is_active`` 标识的数据库记录
    （由任务 5.5 维护），注册表只负责模型类的可插拔登记。
    """

    def __init__(self) -> None:
        self._types: dict[str, type[DefectModel]] = {}

    def register(self, model_type: str, model_class: type[DefectModel]) -> None:
        """登记一个模型类型；重复登记同一类型视为编程错误。"""
        if model_type in self._types:
            raise ValueError(f"模型类型已注册：{model_type}")
        self._types[model_type] = model_class

    def types(self) -> list[str]:
        """返回已登记的类型标识，按字典序排列。"""
        return sorted(self._types)

    def create(self, model_type: str, hyperparams: Mapping[str, Any] | None = None) -> DefectModel:
        """按类型标识构造一个未训练的模型实例。

        ``hyperparams`` 中的非法参数名或越界取值会抛
        :class:`~app.offline.hyperparams.InvalidHyperparameterError`；
        未传时全部取默认值。
        """
        # 延迟导入：hyperparams 需要读取 deep_models 的默认值常量，模块级导入会形成
        # models → hyperparams → deep_models → models 的循环。
        from app.offline.hyperparams import resolve

        try:
            model_class = self._types[model_type]
        except KeyError as exc:
            raise KeyError(f"未注册的模型类型：{model_type}") from exc
        return model_class(resolve(model_type, hyperparams))

    def create_all(
        self, hyperparams: Mapping[str, Mapping[str, Any]] | None = None
    ) -> dict[str, DefectModel]:
        """构造全部已登记类型的未训练实例。

        ``hyperparams`` 按模型类型分别给出参数，例如
        ``{"random_forest": {"n_estimators": 50}}``；未列出的模型取默认值。
        """
        per_type = hyperparams or {}
        return {
            model_type: self.create(model_type, per_type.get(model_type))
            for model_type in self.types()
        }


def default_registry() -> ModelRegistry:
    """构造包含全部 8 种模型的注册表：经典机器学习 4 种 + 深度学习 4 种。

    在函数内导入实现模块，避免与 :class:`ModelRegistry` 的定义形成循环导入。
    """
    from app.offline import classic_models, deep_models

    registry = ModelRegistry()
    for model_type, model_class in {**classic_models.MODELS, **deep_models.MODELS}.items():
        registry.register(model_type, model_class)
    return registry
