"""离线分析层测试：8 种模型的统一接口、注册表、样本适配与训练失败隔离。

验证方式对应任务 5.1（经典机器学习 4 种）、5.2（深度学习 4 种）与 5.6（失败隔离），
并覆盖 `add-szz-labeling` 产出的 ``Sample`` 到模型输入矩阵的衔接。

依赖策略：本模块顶层不导入 numpy / scikit-learn / torch，因此注册表、接口与样本适配
相关的用例在只装 ``.[dev]`` 的环境（CI 即如此）也能运行；真正训练模型的用例按需
``importorskip``，缺少机器学习依赖时跳过。
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.models.model_run import ModelType
from app.offline.artifact import load_model, save_model
from app.offline.classic_models import CLASSIC_MODELS
from app.offline.deep_models import (
    DEEP_MODELS,
    LABEL_SMOOTHING,
    positive_weight,
    smooth_labels,
)
from app.offline.features import ALL_FEATURES
from app.offline.models import DefectModel, ModelRegistry, default_registry
from app.offline.samples import Sample
from app.offline.training import (
    TrainingStatus,
    train_all,
    train_samples,
    training_data_from_samples,
)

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


def _sample(index: int, label: bool = True, *, reversed_keys: bool = False) -> Sample:
    """构造一条样本：第 k 项特征的值就是 k，便于校验适配层是否遵守列序。"""
    pairs = [(name, float(position)) for position, name in enumerate(ALL_FEATURES)]
    if reversed_keys:
        pairs.reverse()
    return Sample(
        commit_hash=f"{index:040x}",
        committed_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index),
        features=dict(pairs),
        label=label,
    )


def _separable_samples(count: int = 40) -> list[Sample]:
    """构造线性可分的合成样本（``Sample`` 形式），用于端到端串联验证。"""
    numpy = pytest.importorskip("numpy", reason='需要机器学习依赖：pip install -e ".[ml]"')
    rng = numpy.random.default_rng(SEED)
    samples: list[Sample] = []
    for index in range(count):
        label = index % 2 == 0
        centre = 1.0 if label else -1.0
        values = rng.normal(loc=centre, scale=0.6, size=len(ALL_FEATURES))
        samples.append(
            Sample(
                commit_hash=f"{index:040x}",
                committed_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index),
                features={
                    name: float(value) for name, value in zip(ALL_FEATURES, values, strict=True)
                },
                label=label,
            )
        )
    return samples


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


def test_positive_weight_matches_class_imbalance() -> None:
    """正例权重 = 负例数 / 正例数；没有正例时不加权。"""
    torch = pytest.importorskip("torch", reason='需要机器学习依赖：pip install -e ".[ml]"')

    target = torch.tensor([[0.0], [0.0], [0.0], [1.0]])
    weight = positive_weight(target, torch)

    assert weight is not None
    # 取平方根：原始比值 3.0 会把输出推饱和，sqrt(3) ≈ 1.732 更平滑
    assert float(weight) == pytest.approx(3.0**0.5)
    assert positive_weight(torch.zeros(4, 1), torch) is None


def test_label_smoothing_maps_hard_targets() -> None:
    """标签平滑口径：0/1 映射为 0.05/0.95；纯函数，不需要 torch。"""
    assert pytest.approx(0.05) == LABEL_SMOOTHING
    assert smooth_labels(0.0) == pytest.approx(0.05)
    assert smooth_labels(1.0) == pytest.approx(0.95)
    # 强度可调，端点对称
    assert smooth_labels(0.0, epsilon=0.1) == pytest.approx(0.1)
    assert smooth_labels(1.0, epsilon=0.1) == pytest.approx(0.9)


def test_deep_models_default_to_hidden_64() -> None:
    """C6：四种深度模型未传超参时隐层统一为 64（与训练页表单默认值一致）。"""
    assert sorted(DEEP_MODELS) == ["cnn", "dnn", "lstm", "transformer"]
    for name, model_class in DEEP_MODELS.items():
        assert model_class().hidden == 64, f"{name} 的默认隐层不是 64"


def test_deep_model_fits_scaler_on_training_data() -> None:
    """标准化器在训练数据上拟合、随模型保存；预测接口直接接收原始量纲特征。

    回归点：14 维里量级大的特征（如 LT 上千）会把语义维度压死。标准化器必须用
    训练集拟合（而不是全量或预测集），否则训练/预测两侧尺度不一致。
    """
    pytest.importorskip("torch", reason='需要机器学习依赖：pip install -e ".[ml]"')
    numpy = pytest.importorskip("numpy")

    features, labels = _dataset()
    model = DEEP_MODELS["dnn"]()
    model.fit(features, labels)

    matrix = numpy.asarray(features, dtype=float)
    assert model._scaler is not None
    assert model._scaler.mean_ == pytest.approx(matrix.mean(axis=0))
    std = matrix.std(axis=0)
    assert model._scaler.scale_ == pytest.approx(numpy.where(std == 0, 1.0, std))

    probabilities = model.predict_proba(features)
    assert len(probabilities) == len(features)
    assert all(0.0 <= probability <= 1.0 for probability in probabilities)


# ------------------------------------------------------------------------ 5.6 失败隔离


class _BrokenModel(DefectModel):
    """故意在训练时抛异常，用于验证单个模型失败不影响其余模型。"""

    name = "broken"
    category = "classic"

    def __init__(self, params=None) -> None:
        self.params = params or {}

    def fit(self, features, labels, *, history=None, on_epoch=None) -> None:
        raise RuntimeError("模拟训练失败")

    def predict_proba(self, features, *, history=None) -> list[float]:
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


# -------------------------------------------------------------- 样本 → 模型输入的衔接


@pytest.mark.parametrize("reversed_keys", [False, True])
def test_feature_columns_follow_the_declared_order(reversed_keys: bool) -> None:
    """列序由 ALL_FEATURES 决定，与特征字典自身的键序无关。

    若改按字典键序取值，同一批样本的列含义会随键出现次序漂移：模型照常训练、
    指标看似正常，但「第 3 列是 NF」已不成立——不报错的静默劣化。
    """
    data = training_data_from_samples([_sample(0, reversed_keys=reversed_keys)])

    assert data.features == [[float(position) for position in range(len(ALL_FEATURES))]]
    assert len(data.features[0]) == DIMS


def test_missing_feature_is_reported_instead_of_filled_with_zero() -> None:
    """特征缺失必须报错并点名，不能补 0 把问题埋进训练集。"""
    sample = _sample(0)
    trimmed = {name: value for name, value in sample.features.items() if name not in {"NF", "REXP"}}

    with pytest.raises(ValueError, match="NF"):
        training_data_from_samples([replace(sample, features=trimmed)])


def test_rows_labels_and_hashes_stay_aligned() -> None:
    """矩阵的行、标签与提交哈希三者逐行对应。"""
    samples = [_sample(index, label=index % 2 == 0) for index in range(4)]

    data = training_data_from_samples(samples)

    assert len(data) == 4
    assert len(data.features) == 4
    assert data.labels == [1, 0, 1, 0]
    assert data.commit_hashes == [sample.commit_hash for sample in samples]


def test_feature_names_can_be_narrowed() -> None:
    """可只取部分特征列，为语义特征集等后续扩展预留。"""
    data = training_data_from_samples([_sample(0)], feature_names=("NF", "LA"))

    # NF 在 ALL_FEATURES 中下标 2、LA 下标 4，而特征值即下标
    assert data.features == [[2.0, 4.0]]


def test_train_samples_composes_adapter_and_training_pipeline() -> None:
    """样本 → 矩阵 → 训练 → 概率：整条链路串联可用。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    samples = _separable_samples()
    registry = ModelRegistry()
    registry.register(ModelType.LOGISTIC.value, CLASSIC_MODELS[ModelType.LOGISTIC.value])

    report = train_samples(samples, registry=registry)

    assert report.failed_types == []
    model = report.models[ModelType.LOGISTIC.value]
    probabilities = model.predict_proba(training_data_from_samples(samples).features)
    assert _accuracy(probabilities, [int(sample.label) for sample in samples]) > 0.9


def test_lstm_consumes_history_window() -> None:
    """LSTM 收到时序上下文时走双输入（历史序列 + 当前特征），预测结果仍合法。"""
    pytest.importorskip("torch", reason='需要机器学习依赖：pip install -e ".[ml]"')

    features, labels = _dataset()
    history = [[0.0] * 140 for _ in features]
    model = DEEP_MODELS["lstm"]()
    model.fit(features, labels, history=history)

    assert model._history_dim == 140
    probabilities = model.predict_proba(features, history=history)
    assert len(probabilities) == len(features)
    assert all(0.0 <= probability <= 1.0 for probability in probabilities)


@pytest.mark.parametrize("model_type", DEEP_TYPES)
def test_deep_model_artifact_round_trip(model_type: str, tmp_path) -> None:
    """深度模型产物必须能保存并重新加载。

    回归点：`nn.Module` 子类若定义在 `_build_network` 函数内部，pickle 无法按
    「模块名 + 类名」定位，产物保存会失败（此前 cnn/lstm/transformer 因此无法生效）。
    """
    pytest.importorskip("torch", reason='需要机器学习依赖：pip install -e ".[ml]"')

    features, labels = _dataset()
    model = DEEP_MODELS[model_type]()
    model.fit(features, labels)

    path = tmp_path / f"{model_type}.pkl"
    save_model(model, path)
    loaded = load_model(path)

    assert loaded.predict_proba(features) == pytest.approx(model.predict_proba(features))
