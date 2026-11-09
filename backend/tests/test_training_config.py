"""训练配置与超参透传测试（C1 相关）。

覆盖：逐模型超参校验（未知/越界/类型）、默认值补齐、超参真正传给模型。
"""

from __future__ import annotations

import pytest

from app.core.errors import ApiError, ErrorCode
from app.offline.models import ModelRegistry
from app.offline.training import train_all
from app.services import training_batches


def test_validate_config_keeps_nested_hyperparams() -> None:
    config = training_batches.validate_config(
        feature_set="kamei14",
        models=["logistic", "dnn"],
        train_ratio=0.7,
        hyperparams={"logistic": {"C": 0.5}, "dnn": {"epochs": 5, "hidden": 32}},
    )

    assert config["hyperparams"]["logistic"] == {"C": 0.5}
    # 未显式给出的参数回落到实现默认值，避免「表单默认 64、实现 16」的漂移
    assert config["hyperparams"]["dnn"] == {
        "epochs": 5,
        "learning_rate": 0.01,
        "hidden": 32,
    }
    # 未传超参的模型也要有完整默认值
    assert config["hyperparams"]["dnn"]["hidden"] == 32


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
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    from app.offline.classic_models import CLASSIC_MODELS

    registry = ModelRegistry()
    registry.register("logistic", CLASSIC_MODELS["logistic"])

    report = train_all(
        [[0.0, 0.1], [1.0, 0.9], [0.2, 0.3], [0.8, 0.7]],
        [0, 1, 0, 1],
        registry=registry,
        hyperparams={"logistic": {"C": 0.25}},
    )

    assert report.models["logistic"].hyperparams["C"] == 0.25
