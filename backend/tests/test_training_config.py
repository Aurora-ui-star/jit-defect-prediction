"""训练配置与超参透传测试（C1 相关）。

覆盖：逐模型超参校验、非法参数拒绝、超参真正传给模型构造函数。
"""

from __future__ import annotations

import pytest

from app.core.errors import ApiError, ErrorCode
from app.offline.models import DefectModel, ModelRegistry
from app.offline.training import train_all
from app.services import training_batches


def test_validate_config_keeps_nested_hyperparams() -> None:
    config = training_batches.validate_config(
        feature_set="kamei14",
        models=["logistic", "dnn"],
        train_ratio=0.7,
        hyperparams={"logistic": {"C": 0.5}, "dnn": {"epochs": 5, "hidden": 32}},
    )

    assert config["hyperparams"] == {
        "logistic": {"C": 0.5},
        "dnn": {"epochs": 5, "hidden": 32},
    }


@pytest.mark.parametrize(
    "hyperparams",
    [
        {"random_forest": {"n_estimators": 100}},  # 未选择的模型
        {"logistic": {"no_such": 1}},  # 不存在的参数
        {"logistic": {"C": 999}},  # 越界
        {"dnn": {"epochs": 1.5}},  # 类型不符（int 参数传小数）
    ],
)
def test_validate_config_rejects_bad_hyperparams(hyperparams: dict) -> None:
    with pytest.raises(ApiError) as exc:
        training_batches.validate_config(
            feature_set="kamei14",
            models=["logistic", "dnn"],
            train_ratio=0.7,
            hyperparams=hyperparams,
        )

    assert exc.value.code is ErrorCode.TRAIN_CONFIG_INVALID


def test_train_all_passes_params_to_model() -> None:
    class CaptureModel(DefectModel):
        name = "capture"
        category = "classic"

        def __init__(self, params=None) -> None:
            self.params = params or {}

        def fit(self, features, labels, *, history=None) -> None:
            return None

        def predict_proba(self, features, *, history=None) -> list[float]:
            return [0.5 for _ in features]

    registry = ModelRegistry()
    registry.register("capture", CaptureModel)

    report = train_all(
        [[0.0], [1.0]],
        [0, 1],
        registry=registry,
        model_params={"capture": {"epochs": 5}},
    )

    assert report.models["capture"].params == {"epochs": 5}
