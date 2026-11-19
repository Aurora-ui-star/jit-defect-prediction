# === AI 辅助说明 ===
# 本文件共 22 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：20 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_normalization_05.md
"""特征归一化（min-max）的纯函数单元测试。

覆盖策略：
- 等价类：正常区间 / 区间退化 / 缺少区间 / 行宽不足；
- 边界值：空矩阵、常数维、空序列的均值与标准差；
- 往返：``bounds_to_config`` 与 ``bounds_from_config`` 必须可逆。
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from app.offline.normalization import (
    _mean_std,
    bounds_from_config,
    bounds_to_config,
    describe,
    fit_bounds,
    scale_for_model,
    scale_rows,
)

NAMES = ("NS", "LA")


# --------------------------------------------------------------------------- #
# _mean_std：空序列与常数序列
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([], (0.0, 0.0)),  # 边界：空序列
        ([2.0, 2.0, 2.0], (2.0, 0.0)),  # 边界：常数序列，标准差为 0
        ([1.0, 2.0, 3.0], (2.0, math.sqrt(2.0 / 3.0))),  # 正常：总体标准差
    ],
)
# 来源：[AI生成-人工修改]
def test_mean_std_uses_population_variance(
    values: list[float], expected: tuple[float, float]
) -> None:
    """等价类：有方差 / 无方差；边界：空序列。"""
    # Arrange：参数已就位
    # Act
    mean, std = _mean_std(values)
    # Assert（已复核）
    assert (mean, std) == pytest.approx(expected)


# --------------------------------------------------------------------------- #
# fit_bounds：逐维 min/max
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_fit_bounds_takes_min_and_max_per_dimension() -> None:
    """正常：每一维取该列的最小值与最大值。"""
    # Arrange
    features = [[1.0, 10.0], [3.0, 4.0], [2.0, 8.0]]

    # Act
    result = fit_bounds(NAMES, features)

    # Assert（已复核）
    assert result == {"NS": (1.0, 3.0), "LA": (4.0, 10.0)}


# 来源：[手写]
def test_fit_bounds_with_empty_matrix_returns_zero_bounds() -> None:
    """没有样本时，每一维的区间都是 (0, 0)。"""
    features: list[list[float]] = []

    result = fit_bounds(NAMES, features)

    # Assert（已复核）
    assert result == {"NS": (0.0, 0.0), "LA": (0.0, 0.0)}


# 来源：[AI生成-人工修改]
def test_fit_bounds_skips_rows_that_are_too_short() -> None:
    """边界：行宽不足时该维只用存在的取值拟合。"""
    # Arrange
    features = [[5.0], [1.0, 9.0]]

    # Act
    result = fit_bounds(NAMES, features)

    # Assert（已复核）
    assert result == {"NS": (1.0, 5.0), "LA": (9.0, 9.0)}


# --------------------------------------------------------------------------- #
# scale_rows：缩放到 [0, 1]
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_scale_rows_maps_bounds_to_zero_and_one() -> None:
    """正常：区间端点缩放到 0 与 1，中间值线性插值。"""
    # Arrange
    features = [[1.0, 0.0], [2.0, 5.0], [3.0, 10.0]]
    bounds = {"NS": (1.0, 3.0), "LA": (0.0, 10.0)}

    # Act
    result = scale_rows(NAMES, features, bounds)

    # Assert（已复核）
    assert result == [[0.0, 0.0], [0.5, 0.5], [1.0, 1.0]]


# 来源：[AI生成-人工修改]
def test_scale_rows_sets_degenerate_dimension_to_zero() -> None:
    """边界：区间退化（max == min）时该维统一置 0，不产生除零。"""
    # Arrange
    features = [[7.0], [7.0]]
    bounds = {"NS": (7.0, 7.0)}

    # Act
    result = scale_rows(("NS",), features, bounds)

    # Assert（已复核）
    assert result == [[0.0], [0.0]]


# 来源：[AI生成-人工修改]
def test_scale_rows_defaults_missing_bounds_to_zero() -> None:
    """边界：特征没有区间记录时置 0，而不是抛 KeyError。"""
    # Arrange
    features = [[5.0]]

    # Act
    result = scale_rows(("NS",), features, {})

    # Assert（已复核）
    assert result == [[0.0]]


# 来源：[AI生成-人工修改]
def test_scale_rows_pads_short_rows_with_zero() -> None:
    """边界：行宽不足时缺失维按 0 参与缩放。"""
    # Arrange
    features = [[3.0]]
    bounds = {"NS": (0.0, 3.0), "LA": (0.0, 3.0)}

    # Act
    result = scale_rows(NAMES, features, bounds)

    # Assert（已复核）
    assert result == [[1.0, 0.0]]


# --------------------------------------------------------------------------- #
# 配置往返：模型产物里保存的区间必须可读回
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_bounds_config_roundtrip() -> None:
    """正常：写入 JSON 结构后能原样读回。"""
    # Arrange
    bounds = {"NS": (1.0, 3.0), "LA": (0.0, 10.0)}

    # Act
    config = {"normalization": bounds_to_config(bounds)}
    result = bounds_from_config(config)

    # Assert（已复核）
    assert result == bounds


@pytest.mark.parametrize(
    "config",
    [
        None,  # 边界：旧模型没有配置
        {},  # 边界：空配置
        {"normalization": "invalid"},  # 边界：类型错误
        {"normalization": {"features": {}}},  # 边界：空区间表
        {"normalization": {"features": {"NS": [1.0]}}},  # 边界：区间长度非法
    ],
)
# 来源：[AI生成-人工修改]
def test_bounds_from_config_returns_none_for_invalid_input(config) -> None:
    """边界：配置缺失或结构非法时返回 None，由调用方按原样处理。"""
    # Arrange：参数已就位
    # Act
    result = bounds_from_config(config)
    # Assert（已复核）
    assert result is None


# --------------------------------------------------------------------------- #
# scale_for_model：推理期复用训练期区间
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_scale_for_model_keeps_features_when_model_has_no_bounds() -> None:
    """边界：模型没有记录区间（旧模型）时原样返回，不改变量纲。"""
    # Arrange
    features = [[2.0]]
    model = SimpleNamespace(config=None)

    # Act
    result = scale_for_model(("NS",), features, model)

    # Assert（已复核）
    assert result is features


# 来源：[AI生成-人工修改]
def test_scale_for_model_applies_stored_bounds() -> None:
    """正常：模型带区间时按同一口径缩放，保证训练与推理同量纲。"""
    # Arrange
    features = [[1.0], [3.0]]
    model = SimpleNamespace(config={"normalization": bounds_to_config({"NS": (1.0, 3.0)})})

    # Act
    result = scale_for_model(("NS",), features, model)

    # Assert（已复核）
    assert result == [[0.0], [1.0]]


# --------------------------------------------------------------------------- #
# describe：归一化前后统计
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_describe_reports_before_and_after_statistics() -> None:
    """正常：输出每一维的区间、前后均值与标准差，并保留 6 位小数。"""
    # Arrange
    features = [[0.0], [10.0]]
    bounds = {"NS": (0.0, 10.0)}

    # Act
    result = describe(("NS",), features, bounds)

    # Assert（已复核）
    summary = result["NS"]
    assert summary["min"] == 0.0
    assert summary["max"] == 10.0
    assert summary["mean_before"] == 5.0
    assert summary["mean_after"] == 0.5
    assert summary["std_before"] == 5.0
    assert summary["std_after"] == 0.5


# 来源：[手写]
def test_describe_with_empty_features_returns_zeros() -> None:
    """没有样本时统计值都是 0，不会报错。"""
    features: list[list[float]] = []

    result = describe(("NS",), features, {"NS": (0.0, 0.0)})

    # Assert（已复核）
    assert result["NS"]["mean_before"] == 0.0
    assert result["NS"]["std_after"] == 0.0


# 来源：[AI生成-人工修改]
def test_describe_single_row_matches_bounds() -> None:
    """边界：只有一行样本时，缩放后取值落在区间端点。"""
    # Act
    stats = describe(NAMES, [[5.0, 20.0]], {"NS": (5.0, 15.0), "LA": (10.0, 20.0)})

    # Assert（已复核）
    assert stats["NS"]["mean_before"] == 5.0
    assert stats["NS"]["mean_after"] == 0.0
    assert stats["LA"]["mean_after"] == 1.0


# 来源：[AI生成-人工修改]
def test_scale_for_model_collapses_degenerate_bounds_to_zero() -> None:
    """边界：模型记录的区间上下界相等时，该维缩放为 0。"""

    class _Model:
        config = {"normalization": {"features": {"NS": [3.0, 3.0], "LA": [0.0, 10.0]}}}

    # Act
    result = scale_for_model(NAMES, [[9.0, 5.0]], _Model())

    # Assert（已复核）
    assert result == [[0.0, 0.5]]
