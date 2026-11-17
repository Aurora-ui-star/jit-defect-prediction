"""经典模型的类别不平衡处理：正例稀少时给正类更高权重。"""

from __future__ import annotations

import pytest

from app.offline.classic_models import (
    LogisticRegressionModel,
    NaiveBayesModel,
    RandomForestModel,
    XGBoostModel,
)


def _imbalanced_data():
    # 20 条样本里只有 2 条正例，模拟缺陷提交占比很低的情况。
    features = [[float(index), float(index % 3)] for index in range(20)]
    labels = [1, 1] + [0] * 18
    return features, labels


def test_logistic_and_random_forest_use_balanced_weights() -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    features, labels = _imbalanced_data()

    logistic = LogisticRegressionModel()
    logistic.fit(features, labels)
    assert logistic._estimator.class_weight == "balanced"

    forest = RandomForestModel()
    forest.fit(features, labels)
    assert forest._estimator.class_weight == "balanced_subsample"


def test_xgboost_uses_negative_positive_ratio() -> None:
    pytest.importorskip("xgboost", reason='需要机器学习依赖：pip install -e ".[ml]"')
    features, labels = _imbalanced_data()

    model = XGBoostModel()
    model.fit(features, labels)

    assert model._estimator.scale_pos_weight == pytest.approx(9.0)


def test_naive_bayes_uses_balanced_priors() -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    features, labels = _imbalanced_data()

    model = NaiveBayesModel()
    model.fit(features, labels)

    assert list(model._estimator.priors) == pytest.approx([0.5, 0.5])
