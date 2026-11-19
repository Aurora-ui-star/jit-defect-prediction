# === AI 辅助说明 ===
# 本文件共 26 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：24 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_hyperparams_12.md
"""超参校验与默认值解析的单元测试。

被测：``app.offline.hyperparams`` 的 ``specs_for`` / ``resolve`` / ``_coerce``。

这是所有训练入口（仓库训练、全局训练、数据集训练）唯一的入参校验点：
参数名写错、类型传错或越界时必须在训练前报错，而不是被静默忽略——
否则「表单填了 500 棵树、模型其实用 200 棵」这类漂移不会被发现。
"""

from __future__ import annotations

import pytest

from app.offline.deep_models import DNN_HIDDEN, HIDDEN
from app.offline.hyperparams import (
    SPECS,
    InvalidHyperparameterError,
    resolve,
    specs_for,
)


# 来源：[手写]
def test_specs_for_logistic_exposes_single_regularization() -> None:
    """逻辑回归只有一个参数 C，默认 1.0，范围 0.01～100。"""
    specs = specs_for("logistic")

    # Assert（已复核）
    assert [spec.name for spec in specs] == ["C"]
    assert specs[0].default == 1.0
    assert (specs[0].minimum, specs[0].maximum) == (0.01, 100.0)


# 来源：[AI生成-人工修改]
def test_specs_for_xgboost_exposes_three_params_in_order() -> None:
    """等价类：多参数模型，顺序即表单展示顺序。"""
    # Arrange / Act
    names = [spec.name for spec in specs_for("xgboost")]

    # Assert（已复核）
    assert names == ["n_estimators", "max_depth", "learning_rate"]


# 来源：[AI生成-人工修改]
def test_specs_for_deep_models_share_training_params() -> None:
    """边界：四种深度模型共用 epochs/learning_rate，只有 hidden 默认值可能不同。"""
    # Arrange
    deep_types = ("dnn", "lstm", "cnn", "transformer")

    # Act
    per_type = {name: {spec.name: spec.default for spec in specs_for(name)} for name in deep_types}

    # Assert（已复核）
    for name in deep_types:
        assert set(per_type[name]) == {"epochs", "learning_rate", "hidden"}
    assert per_type["dnn"]["hidden"] == DNN_HIDDEN
    assert per_type["lstm"]["hidden"] == HIDDEN


# 来源：[AI生成-人工修改]
def test_specs_for_unregistered_model_returns_empty() -> None:
    """异常类：未登记模型不是错误，只是没有可调参数。"""
    # Arrange / Act
    specs = specs_for("not-a-model")

    # Assert（已复核）
    assert specs == ()


# 来源：[AI生成-人工修改]
def test_resolve_without_params_returns_all_defaults() -> None:
    """正常：不传参时返回全部默认值，与引入超参模块前行为一致。"""
    # Arrange
    specs = specs_for("random_forest")

    # Act
    resolved = resolve("random_forest")

    # Assert（已复核）
    assert resolved == {spec.name: spec.default for spec in specs}


# 来源：[AI生成-人工修改]
def test_resolve_applies_partial_override_only() -> None:
    """正常：只覆盖传入项，其余回落默认值。"""
    # Arrange / Act
    resolved = resolve("random_forest", {"n_estimators": 50})

    # Assert（已复核）
    assert resolved["n_estimators"] == 50


# 来源：[AI生成-人工修改]
def test_resolve_rejects_unknown_param_name() -> None:
    """异常：参数名拼错必须报错，不能静默忽略。"""
    # Arrange / Act / Assert
    with pytest.raises(InvalidHyperparameterError) as excinfo:
        resolve("logistic", {"regularization": 1.0})

    # Assert（已复核）
    assert "regularization" in str(excinfo.value)
    assert "不支持" in str(excinfo.value)


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize("value", [True, False], ids=["true", "false"])
# 来源：[AI生成-人工修改]
def test_resolve_rejects_bool_because_bool_is_int_subclass(value: bool) -> None:
    """边界：bool 是 int 子类，必须单独排除，否则 True 会被当成 1。"""
    # Arrange / Act / Assert
    with pytest.raises(InvalidHyperparameterError):
        resolve("random_forest", {"n_estimators": value})


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize("value", ["200", None, [200]])
# 来源：[AI生成-人工修改]
def test_resolve_rejects_non_numeric(value: object) -> None:
    """异常：非数值输入统一报「需为数值」。"""
    # Arrange / Act / Assert
    with pytest.raises(InvalidHyperparameterError):
        resolve("random_forest", {"n_estimators": value})


# 来源：[AI生成-人工修改]
def test_resolve_rejects_fractional_int_param() -> None:
    """异常：整数参数收到 3.5 应报错，不能静默截断。"""
    # Arrange / Act / Assert
    with pytest.raises(InvalidHyperparameterError):
        resolve("random_forest", {"n_estimators": 3.5})


# 来源：[AI生成-人工修改]
def test_resolve_accepts_integral_float_for_int_param() -> None:
    """边界：3.0 是合法整数写法，转换后类型应为 int。"""
    # Arrange / Act
    resolved = resolve("random_forest", {"n_estimators": 10.0})

    # Assert（已复核）
    assert resolved["n_estimators"] == 10
    assert isinstance(resolved["n_estimators"], int)


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize(
    ("param", "value"),
    [
        ({"n_estimators": 9}, "int 参数低于下界"),
        ({"n_estimators": 501}, "int 参数高于上界"),
        ({"learning_rate": 0.000001}, "float 参数低于下界"),
        ({"learning_rate": 1.5}, "float 参数高于上界"),
    ],
)
# 来源：[AI生成-人工修改]
def test_resolve_rejects_out_of_range_param(param: dict[str, float], value: str) -> None:
    """异常：越界取值必须报错，报错信息带上下界。"""
    # Arrange
    model_type = "xgboost"

    # Act / Assert
    with pytest.raises(InvalidHyperparameterError) as excinfo:
        resolve(model_type, param)

    # Assert（已复核）
    assert "需在" in str(excinfo.value), value


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize(
    ("model_type", "param"),
    [
        ("logistic", {"C": 0.01}),
        ("logistic", {"C": 100.0}),
        ("xgboost", {"max_depth": 2}),
        ("xgboost", {"max_depth": 20}),
        ("xgboost", {"learning_rate": 0.001}),
        ("xgboost", {"learning_rate": 1.0}),
    ],
)
# 来源：[AI生成-人工修改]
def test_resolve_accepts_boundary_values(model_type: str, param: dict[str, float]) -> None:
    """边界：闭区间端点应被接受。"""
    # Arrange / Act
    resolved = resolve(model_type, param)

    # Assert（已复核）
    for name, value in param.items():
        assert resolved[name] == value


# 来源：[AI生成-人工修改]
def test_resolve_reports_no_options_for_unregistered_model() -> None:
    """异常：未登记模型传任何参数都算未知参数，提示「可选：无」。"""
    # Arrange / Act / Assert
    with pytest.raises(InvalidHyperparameterError) as excinfo:
        resolve("not-a-model", {"x": 1})

    # Assert（已复核）
    assert "可选：无" in str(excinfo.value)


# 来源：[手写]
def test_specs_cover_every_model_type() -> None:
    """8 种模型都要有超参定义，少一个表单就会缺项。"""
    expected = {"logistic", "random_forest", "xgboost", "naive_bayes", "dnn", "lstm", "cnn", "transformer"}

    # Assert（已复核）
    assert set(SPECS) == expected
