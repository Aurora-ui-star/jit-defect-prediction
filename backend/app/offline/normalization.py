"""特征归一化：min-max 区间缩放（验收图 1 的「归一化处理」）。

归一化的两个使用场景口径不同，本模块用同一套函数支撑，但由调用方决定拟合范围：

- **清洗记录**（`app.services.cleaning`）：按当前全量未排除样本拟合，只用于展示
  「归一化这一步做了什么」，是诊断口径，不参与训练；
- **训练**（`app.services.training_batches` 与离线管线）：只用训练集拟合，再变换
  训练集与测试集，避免测试集信息通过 min/max 泄漏到训练过程。

区间退化（某维最大值等于最小值，例如整个仓库的 FIX 都为 0）时统一缩放到 0，
不产生除零。拟合结果以 ``{特征名: [min, max]}`` 形式随模型保存到
``model_run.config["normalization"]``，推理阶段据此变换，保证训练与推理同量纲。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from app.offline.models import Features

Bounds = dict[str, tuple[float, float]]
"""特征名 → (min, max)。"""


def _mean_std(values: Sequence[float]) -> tuple[float, float]:
    """均值与标准差（总体口径）；空序列返回 (0, 0)。"""
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return mean, math.sqrt(variance)


def fit_bounds(feature_names: Sequence[str], features: Features) -> Bounds:
    """按给定样本拟合每一维的 min-max 区间；某维没有取值时区间为 (0, 0)。"""
    bounds: Bounds = {}
    for index, name in enumerate(feature_names):
        column = [row[index] for row in features if index < len(row)]
        if not column:
            bounds[name] = (0.0, 0.0)
            continue
        bounds[name] = (min(column), max(column))
    return bounds


def scale_rows(
    feature_names: Sequence[str],
    features: Features,
    bounds: Mapping[str, tuple[float, float]],
) -> list[list[float]]:
    """按区间把特征矩阵缩放到 [0, 1]；区间退化时该维置 0。"""
    scaled: list[list[float]] = []
    for row in features:
        values: list[float] = []
        for index, name in enumerate(feature_names):
            value = row[index] if index < len(row) else 0.0
            low, high = bounds.get(name, (0.0, 0.0))
            values.append(0.0 if high <= low else (value - low) / (high - low))
        scaled.append(values)
    return scaled


def bounds_to_config(bounds: Mapping[str, tuple[float, float]]) -> dict:
    """把区间转成可写入 JSON 列的结构。"""
    return {"features": {name: [low, high] for name, (low, high) in bounds.items()}}


def bounds_from_config(config: Mapping | None) -> Bounds | None:
    """从模型配置读取归一化区间；没有该键（旧模型或未启用）时返回 None。"""
    if not config:
        return None
    block = config.get("normalization")
    if not isinstance(block, Mapping):
        return None
    raw = block.get("features")
    if not isinstance(raw, Mapping) or not raw:
        return None

    bounds: Bounds = {}
    for name, pair in raw.items():
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            bounds[str(name)] = (float(pair[0]), float(pair[1]))
    return bounds or None


def scale_for_model(
    feature_names: Sequence[str],
    features: Features,
    model_run: object,
) -> Features:
    """推理阶段按模型自带的统计量变换特征；模型没有记录时原样返回。"""
    config = getattr(model_run, "config", None)
    block = config.get("normalization") if isinstance(config, Mapping) else None
    method = block.get("method") if isinstance(block, Mapping) else None
    if method == "z-score":
        stats = standardizer_from_config(config)
        return standardize_rows(feature_names, features, stats) if stats else features
    bounds = bounds_from_config(config)
    if bounds is None:
        return features
    return scale_rows(feature_names, features, bounds)


def fit_standardizer(
    feature_names: Sequence[str], features: Features
) -> dict[str, tuple[float, float]]:
    """按训练集拟合每一维的均值与标准差；标准差为 0 时置 1。"""
    stats: dict[str, tuple[float, float]] = {}
    for index, name in enumerate(feature_names):
        column = [row[index] for row in features if index < len(row)]
        if not column:
            stats[name] = (0.0, 1.0)
            continue
        mean = sum(column) / len(column)
        variance = sum((value - mean) ** 2 for value in column) / len(column)
        stats[name] = (mean, variance**0.5 or 1.0)
    return stats


def standardize_rows(
    feature_names: Sequence[str],
    features: Features,
    stats: Mapping[str, tuple[float, float]],
) -> list[list[float]]:
    """按 z-score 变换特征矩阵。"""
    scaled: list[list[float]] = []
    for row in features:
        values: list[float] = []
        for index, name in enumerate(feature_names):
            value = row[index] if index < len(row) else 0.0
            mean, std = stats.get(name, (0.0, 1.0))
            values.append(0.0 if std == 0 else (value - mean) / std)
        scaled.append(values)
    return scaled


def standardizer_to_config(stats: Mapping[str, tuple[float, float]]) -> dict:
    """把 z-score 统计量转成可写入 JSON 列的结构。"""
    return {"features": {name: [mean, std] for name, (mean, std) in stats.items()}}


def standardizer_from_config(config: Mapping | None) -> dict[str, tuple[float, float]] | None:
    """从模型配置读取 z-score 统计量；没有该键时返回 None。"""
    if not config:
        return None
    block = config.get("normalization")
    if not isinstance(block, Mapping):
        return None
    raw = block.get("features")
    if not isinstance(raw, Mapping) or not raw:
        return None
    stats: dict[str, tuple[float, float]] = {}
    for name, pair in raw.items():
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            stats[str(name)] = (float(pair[0]), float(pair[1]))
    return stats or None


def describe(
    feature_names: Sequence[str],
    features: Features,
    bounds: Mapping[str, tuple[float, float]],
) -> dict:
    """生成归一化前后统计：区间 + 每一维的均值与标准差对比。

    这是清洗记录里展示用的诊断口径：``before`` 取原始取值，``after`` 取缩放后的
    取值，两者样本集合相同，因此可以直接看出量纲被拉平的程度。
    """
    columns_before = {
        name: [row[index] for row in features if index < len(row)]
        for index, name in enumerate(feature_names)
    }
    scaled = scale_rows(feature_names, features, bounds)
    columns_after = {
        name: [row[index] for row in scaled if index < len(row)]
        for index, name in enumerate(feature_names)
    }

    summary: dict[str, dict[str, float]] = {}
    for name in feature_names:
        mean_before, std_before = _mean_std(columns_before.get(name, []))
        mean_after, std_after = _mean_std(columns_after.get(name, []))
        low, high = bounds.get(name, (0.0, 0.0))
        summary[name] = {
            "min": low,
            "max": high,
            "mean_before": round(mean_before, 6),
            "std_before": round(std_before, 6),
            "mean_after": round(mean_after, 6),
            "std_after": round(std_after, 6),
        }
    return summary
