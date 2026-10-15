"""离线分析层测试：8 种模型的统一接口、注册表与训练失败隔离。

验证方式对应任务 5.1（经典机器学习 4 种）、5.2（深度学习 4 种）与 5.6（失败隔离）。

依赖策略：本模块顶层不导入 numpy / scikit-learn / torch，因此注册表与接口相关的
用例在只装 ``.[dev]`` 的环境（CI 即如此）也能运行；真正训练模型的用例按需
``importorskip``，缺少机器学习依赖时跳过。
"""

from __future__ import annotations

import pytest

from app.models.model_run import ModelType
from app.offline.classic_models import CLASSIC_MODELS
from app.offline.deep_models import DEEP_MODELS
from app.offline.models import DefectModel, ModelRegistry, default_registry
from app.offline.training import TrainingStatus, train_all

SEED = 20261015
DIMS = 14
"""Kamei 14 维；语义特征集下维度会更大，此处以专家特征集为准。"""

CLASSIC_TYPES = sorted(CLASSIC_MODELS)
DEEP_TYPES = sorted(DEEP_MODELS)
ALL_TYPES = default_registry().types()


def _dataset(positives: int = 40, negatives: int = 40, dims: int = DIMS):
    """构造线性可分的合成样本，供「可训练并输出概率」的验证使用。

    正类各维整体右移、负类左移，两类在 14 维上高度可分，经典与深度模型都应能学到。
    真实带标签样本由 `add-szz-labeling` 引入（公开数据集或 SZZ 标注）。
    """
    numpy = pytest.importorskip("numpy", reason='需要机器学习依赖：pip install -e ".[ml]"')
    rng = numpy.random.default_rng(SEED)
    positive = rng.normal(loc=1.0, scale=0.6, size=(positives, dims))
    negative = rng.normal(loc=-1.0, scale=0.6, size=(negatives, dims))
    features = numpy.vstack([positive, negative]).tolist()
    labels = [1] * positives + [0] * negatives
    return features, labels


def _accuracy(probabilities: list[float], labels: list[int]) -> float:
    """按 0.5 阈值把概率转成预测，返回准确率。"""
    correct = sum(
        (probability >= 0.5) == bool(label)
        for probability, label in zip(probabilities, labels, strict=True)
    )
    return correct / len(labels)


# --------------------------------------------------------------------------- 接口与注册表


def test_registry_contains_every_model_type() -> None:
    """默认注册表恰好覆盖 model_run.model_type 的全部 8 种取值。"""
    assert default_registry().types() == sorted(member.value for member in ModelType)


def test_registry_creates_unfitted_instances() -> None:
    """create_all 为每种类型构造一个未训练实例，并带正确的类别标识。"""
    registry = default_registry()
    models = registry.create_all()

    assert set(models) == set(registry.types())
    assert len(models) == 8
    for model in models.values():
        assert isinstance(model, DefectModel)
    assert {models[t].category for t in CLASSIC_TYPES} == {"classic"}
    assert {models[t].category for t in DEEP_TYPES} == {"deep"}


def test_registry_rejects_duplicate_registration() -> None:
    """重复登记同一类型属于编程错误，必须报错而不是静默覆盖。"""
    registry = ModelRegistry()
    registry.register(ModelType.LOGISTIC.value, CLASSIC_MODELS[ModelType.LOGISTIC.value])

    with pytest.raises(ValueError, match="已注册"):
        registry.register(ModelType.LOGISTIC.value, CLASSIC_MODELS[ModelType.LOGISTIC.value])


def test_registry_rejects_unknown_type() -> None:
    """请求未登记的类型时给出明确错误。"""
    with pytest.raises(KeyError, match="未注册"):
        ModelRegistry().create("no-such-model")


@pytest.mark.parametrize("model_type", ALL_TYPES)
def test_models_refuse_to_predict_before_training(model_type: str) -> None:
    """未训练的模型必须报错，而不是返回无意义的概率。"""
    model = default_registry().create(model_type)

    with pytest.raises(RuntimeError, match="尚未训练"):
        model.predict_proba([[0.0] * DIMS])


def test_explain_is_pending_the_risk_explanation_change() -> None:
    """explain（SHAP 归因）的契约由 add-risk-explanation 引入，当前应明确报错。"""
    model = CLASSIC_MODELS[ModelType.LOGISTIC.value]()

    with pytest.raises(NotImplementedError, match="add-risk-explanation"):
        model.explain([[0.0] * DIMS])


# ------------------------------------------------------------------- 5.1 经典机器学习模型


@pytest.mark.parametrize("model_type", CLASSIC_TYPES)
def test_classic_model_trains_and_learns_separable_pattern(model_type: str) -> None:
    """四种经典模型都能完成训练、输出 [0,1] 概率，并学到可分模式。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    if model_type == ModelType.XGBOOST.value:
        pytest.importorskip("xgboost", reason='需要机器学习依赖：pip install -e ".[ml]"')

    features, labels = _dataset()
    model = CLASSIC_MODELS[model_type]()
    model.fit(features, labels)
    probabilities = model.predict_proba(features)

    assert len(probabilities) == len(labels)
    assert all(0.0 <= probability <= 1.0 for probability in probabilities)
    assert _accuracy(probabilities, labels) > 0.9


# ---------------------------------------------------------------------- 5.2 深度学习模型


@pytest.mark.parametrize("model_type", DEEP_TYPES)
def test_deep_model_trains_and_outputs_probabilities(model_type: str) -> None:
    """四种深度模型都能完成训练、输出 [0,1] 概率，且输出随输入变化。"""
    pytest.importorskip("torch", reason='需要机器学习依赖：pip install -e ".[ml]"')

    features, labels = _dataset()
    model = DEEP_MODELS[model_type]()
    model.fit(features, labels)
    probabilities = model.predict_proba(features)

    assert len(probabilities) == len(labels)
    assert all(0.0 <= probability <= 1.0 for probability in probabilities)
    # 恒定输出说明网络没有真正参与预测，等同未训练
    assert max(probabilities) - min(probabilities) > 1e-6


# ------------------------------------------------------------------------ 5.6 失败隔离


class _BrokenModel(DefectModel):
    """故意在训练时抛异常，用于验证单个模型失败不影响其余模型。"""

    name = "broken"
    category = "classic"

    def fit(self, features, labels) -> None:
        raise RuntimeError("模拟训练失败")

    def predict_proba(self, features) -> list[float]:
        return []


def test_train_all_isolates_a_failing_model() -> None:
    """任务 5.6：一个模型抛异常后，其余模型仍完成训练并被登记。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')

    features, labels = _dataset()
    registry = ModelRegistry()
    registry.register(ModelType.LOGISTIC.value, CLASSIC_MODELS[ModelType.LOGISTIC.value])
    registry.register(_BrokenModel.name, _BrokenModel)

    report = train_all(features, labels, registry=registry)

    assert report.succeeded_types == [ModelType.LOGISTIC.value]
    assert report.failed_types == [_BrokenModel.name]
    assert set(report.models) == set(report.succeeded_types)

    outcome = next(o for o in report.outcomes if o.model_type == _BrokenModel.name)
    assert outcome.status is TrainingStatus.FAILED
    assert "模拟训练失败" in (outcome.error or "")
    assert not outcome.succeeded
    assert report.error_of(ModelType.LOGISTIC.value) is None


def test_train_all_trains_every_registered_model() -> None:
    """默认注册表的 8 种模型全部训练成功——任务 5.1 与 5.2 的合并验收。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    pytest.importorskip("xgboost", reason='需要机器学习依赖：pip install -e ".[ml]"')
    pytest.importorskip("torch", reason='需要机器学习依赖：pip install -e ".[ml]"')

    features, labels = _dataset()
    report = train_all(features, labels)

    assert report.failed_types == [], report.outcomes
    assert len(report.succeeded_types) == 8
    assert set(report.models) == set(default_registry().types())
