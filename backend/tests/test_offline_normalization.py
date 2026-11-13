"""归一化工具测试：区间拟合、变换、配置往返与退化区间。"""

from __future__ import annotations

from app.offline.normalization import (
    bounds_from_config,
    bounds_to_config,
    describe,
    fit_bounds,
    scale_for_model,
    scale_rows,
)

NAMES = ["f1_ns", "f5_la"]


def test_fit_bounds_takes_min_and_max_per_feature() -> None:
    features = [[1.0, 10.0], [3.0, 20.0], [2.0, 30.0]]

    bounds = fit_bounds(NAMES, features)

    assert bounds == {"f1_ns": (1.0, 3.0), "f5_la": (10.0, 30.0)}


def test_fit_bounds_returns_zero_range_for_empty_column() -> None:
    bounds = fit_bounds(NAMES, [])

    assert bounds == {"f1_ns": (0.0, 0.0), "f5_la": (0.0, 0.0)}


def test_scale_rows_maps_to_unit_interval() -> None:
    bounds = {"f1_ns": (1.0, 3.0), "f5_la": (10.0, 30.0)}

    scaled = scale_rows(NAMES, [[1.0, 10.0], [3.0, 30.0], [2.0, 20.0]], bounds)

    assert scaled == [[0.0, 0.0], [1.0, 1.0], [0.5, 0.5]]


def test_scale_rows_zeroes_degenerate_feature() -> None:
    bounds = {"f1_ns": (2.0, 2.0), "f5_la": (10.0, 30.0)}

    scaled = scale_rows(NAMES, [[2.0, 20.0]], bounds)

    assert scaled == [[0.0, 0.5]]


def test_scale_rows_pads_missing_feature_with_zero() -> None:
    """行宽不足时补 0，避免推理阶段因某维缺失整行报错。"""
    bounds = {"f1_ns": (0.0, 1.0), "f5_la": (0.0, 1.0)}

    assert scale_rows(NAMES, [[1.0]], bounds) == [[1.0, 0.0]]


def test_bounds_config_roundtrip() -> None:
    bounds = {"f1_ns": (1.5, 3.25), "f5_la": (0.0, 30.0)}

    config = {"normalization": bounds_to_config(bounds)}

    assert config == {"normalization": {"features": {"f1_ns": [1.5, 3.25], "f5_la": [0.0, 30.0]}}}
    assert bounds_from_config(config) == bounds


def test_bounds_from_config_returns_none_without_interval() -> None:
    assert bounds_from_config({}) is None
    assert bounds_from_config({"normalization": {}}) is None
    assert bounds_from_config({"normalization": {"features": {}}}) is None


class _Model:
    def __init__(self, config: dict | None) -> None:
        self.config = config


def test_scale_for_model_leaves_legacy_model_untouched() -> None:
    features = [[5.0, 50.0]]

    assert scale_for_model(NAMES, features, _Model(None)) == features
    assert scale_for_model(NAMES, features, _Model({"metrics_source": "test_split"})) == features


def test_scale_for_model_uses_stored_bounds() -> None:
    model = _Model(
        {"normalization": bounds_to_config({"f1_ns": (0.0, 10.0), "f5_la": (0.0, 50.0)})}
    )

    scaled = scale_for_model(NAMES, [[5.0, 25.0]], model)

    assert scaled == [[0.5, 0.5]]


def test_describe_reports_before_and_after_statistics() -> None:
    features = [[1.0, 10.0], [3.0, 30.0]]
    bounds = fit_bounds(NAMES, features)

    described = describe(NAMES, features, bounds)

    first = described["f1_ns"]
    assert first["min"] == 1.0
    assert first["max"] == 3.0
    assert first["mean_before"] == 2.0
    assert first["std_before"] == 1.0
    assert first["mean_after"] == 0.5
    assert first["std_after"] == 0.5
