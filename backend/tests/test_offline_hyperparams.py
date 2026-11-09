"""训练超参可配置（任务 C1）的测试。

覆盖四层：

1. 校验：默认值补齐、非法参数名、类型不符、取值越界；
2. 参数确实传到了算法实现里（而不只是存进属性）；
3. 深度模型的三个训练参数可覆盖；
4. 某个模型参数非法时，只有该模型失败，其余模型照常训练——与「单模型失败隔离」一致。
"""

from __future__ import annotations

import pytest

from app.models.model_run import ModelType
from app.offline.classic_models import LogisticRegressionModel, RandomForestModel
from app.offline.deep_models import (
    DNN_HIDDEN,
    HIDDEN,
    CNNModel,
    DNNModel,
    LSTMModel,
    TransformerModel,
)
from app.offline.hyperparams import InvalidHyperparameterError, resolve, specs_for
from app.offline.models import ModelRegistry
from app.offline.training import TrainingStatus, train_all

SKLEARN_REASON = '需要机器学习依赖：pip install -e ".[ml]"'


class TestResolve:
    """默认值补齐与参数校验。"""

    def test_未传参数时全部取默认值(self) -> None:
        resolved = resolve(ModelType.RANDOM_FOREST.value)

        assert resolved == {"n_estimators": 200}

    def test_只覆盖传入的项_其余仍为默认值(self) -> None:
        resolved = resolve(ModelType.XGBOOST.value, {"max_depth": 8})

        assert resolved["max_depth"] == 8
        assert resolved["n_estimators"] == 200
        assert resolved["learning_rate"] == pytest.approx(0.3)

    def test_整数参数接受整数值的浮点(self) -> None:
        resolved = resolve(ModelType.RANDOM_FOREST.value, {"n_estimators": 50.0})

        assert resolved["n_estimators"] == 50

    def test_未知参数名被拒绝(self) -> None:
        with pytest.raises(InvalidHyperparameterError, match="n_tree"):
            resolve(ModelType.RANDOM_FOREST.value, {"n_tree": 10})

    def test_越界被拒绝(self) -> None:
        with pytest.raises(InvalidHyperparameterError, match="n_estimators"):
            resolve(ModelType.RANDOM_FOREST.value, {"n_estimators": 5000})

    def test_下界越界同样被拒绝(self) -> None:
        with pytest.raises(InvalidHyperparameterError, match="epochs"):
            resolve(ModelType.DNN.value, {"epochs": 0})

    def test_非整数被拒绝(self) -> None:
        with pytest.raises(InvalidHyperparameterError, match="整数"):
            resolve(ModelType.RANDOM_FOREST.value, {"n_estimators": 10.5})

    def test_布尔值不当作数字(self) -> None:
        # bool 是 int 的子类，若不单独排除，True 会被当成 1 悄悄通过
        with pytest.raises(InvalidHyperparameterError, match="数值"):
            resolve(ModelType.DNN.value, {"hidden": True})

    def test_字符串被拒绝(self) -> None:
        with pytest.raises(InvalidHyperparameterError, match="数值"):
            resolve(ModelType.DNN.value, {"epochs": "很多"})

    def test_未登记的模型没有参数(self) -> None:
        assert specs_for("not_a_model") == ()


@pytest.fixture(scope="module")
def data() -> tuple[list[list[float]], list[int]]:
    """两维特征、两类标签的小样本，足够让经典模型跑起来。"""
    features = [[float(i % 5), float(i % 3)] for i in range(40)]
    labels = [i % 2 for i in range(40)]
    return features, labels


class TestParamsReachModel:
    """参数必须真的作用到算法实现上，而不只是记在属性里。"""

    def test_随机森林的树数量参数生效(self, data) -> None:
        pytest.importorskip("sklearn", reason=SKLEARN_REASON)
        features, labels = data
        model = RandomForestModel(resolve(ModelType.RANDOM_FOREST.value, {"n_estimators": 10}))

        model.fit(features, labels)

        assert len(model._estimator.estimators_) == 10  # noqa: SLF001 - 断言参数确实传给了估计器

    def test_不传参数时保持原有树数量(self, data) -> None:
        pytest.importorskip("sklearn", reason=SKLEARN_REASON)
        features, labels = data
        model = RandomForestModel(resolve(ModelType.RANDOM_FOREST.value))

        model.fit(features, labels)

        assert len(model._estimator.estimators_) == 200  # noqa: SLF001

    def test_逻辑回归的正则化强度生效(self, data) -> None:
        pytest.importorskip("sklearn", reason=SKLEARN_REASON)
        features, labels = data
        model = LogisticRegressionModel(resolve(ModelType.LOGISTIC.value, {"C": 0.5}))

        model.fit(features, labels)

        assert model._estimator.get_params()["C"] == 0.5  # noqa: SLF001


class TestDeepParams:
    """深度模型的 epochs / learning_rate / hidden 可覆盖，默认值不变。"""

    @pytest.mark.parametrize("model_class", [DNNModel, LSTMModel, CNNModel, TransformerModel])
    def test_三个参数可覆盖(self, model_class) -> None:
        model = model_class(
            resolve(
                model_class.name,
                {"epochs": 5, "learning_rate": 0.002, "hidden": 32},
            )
        )

        assert model.epochs == 5
        assert model.learning_rate == pytest.approx(0.002)
        assert model.hidden == 32

    @pytest.mark.parametrize(
        ("model_class", "expected_hidden"),
        [
            (DNNModel, DNN_HIDDEN),
            (LSTMModel, HIDDEN),
            (CNNModel, HIDDEN),
            (TransformerModel, HIDDEN),
        ],
    )
    def test_默认值沿用各模型原有常量(self, model_class, expected_hidden) -> None:
        model = model_class(resolve(model_class.name))

        assert model.epochs == 30
        assert model.learning_rate == pytest.approx(0.01)
        assert model.hidden == expected_hidden


class TestTrainingIsolation:
    """一个模型的超参非法，不应影响其余模型训练。"""

    def test_非法参数只让该模型失败(self) -> None:
        pytest.importorskip("sklearn", reason=SKLEARN_REASON)
        registry = ModelRegistry()
        registry.register(ModelType.LOGISTIC.value, LogisticRegressionModel)
        registry.register(ModelType.RANDOM_FOREST.value, RandomForestModel)
        features = [[float(i % 5), float(i % 3)] for i in range(40)]
        labels = [i % 2 for i in range(40)]

        report = train_all(
            features,
            labels,
            registry=registry,
            hyperparams={"logistic": {"C": 99999}},
        )

        outcomes = {outcome.model_type: outcome for outcome in report.outcomes}
        assert outcomes[ModelType.LOGISTIC.value].status is TrainingStatus.FAILED
        assert "C" in (outcomes[ModelType.LOGISTIC.value].error or "")
        assert outcomes[ModelType.RANDOM_FOREST.value].status is TrainingStatus.OK
