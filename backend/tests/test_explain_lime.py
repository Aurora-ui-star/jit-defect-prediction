"""LIME 归因与 XAI 方法切换测试（C3）。

覆盖：

- LIME 在固定随机种子下可复现（前端刷新不会让条形图跳动）；
- LIME 只产出与特征数等长的贡献度，并沿用与 SHAP 相同的排序/兜底链路；
- `explain(method=...)` 在两种方法之间切换，返回结构逐字段一致；
- 非法方法名报错；逐维语义列名可被识别为旧口径。
"""

from __future__ import annotations

import pytest

from app.models.feature_vector import FEATURE_NAMES
from app.offline import (
    AttributionMethod,
    DefectModel,
    RiskFactor,
    attribute_lime,
    build_top_factors,
    explain,
    has_raw_semantic_dimensions,
    is_semantic_feature,
)

DIMS = len(FEATURE_NAMES)


class _LinearDummy(DefectModel):
    """对前若干维线性加权后过 sigmoid 的占位模型，不依赖 sklearn / torch。"""

    name = "linear-dummy"
    category = "classic"

    def fit(self, features, labels) -> None:  # pragma: no cover - 测试中不使用
        raise NotImplementedError

    def predict_proba(self, features) -> list[float]:
        numpy = pytest.importorskip("numpy")
        array = numpy.asarray(features, dtype=float)
        # 前三列权重为正、其后为负，保证既有正贡献也有负贡献
        weights = numpy.array([1.0, 0.8, 0.6] + [-0.2] * (array.shape[1] - 3))
        logits = array @ weights
        return (1.0 / (1.0 + numpy.exp(-logits))).tolist()


def _background(dims: int = DIMS, rows: int = 40) -> list[list[float]]:
    numpy = pytest.importorskip("numpy")
    rng = numpy.random.default_rng(20261109)
    return rng.normal(size=(rows, dims)).tolist()


# ------------------------------------------------------------------ LIME 本体


def test_lime_is_deterministic_for_same_seed() -> None:
    """同一输入、同一种子重复调用得到完全相同的贡献度。"""
    pytest.importorskip("numpy")
    row = _background(rows=1)[0]
    background = _background()

    first = attribute_lime(_LinearDummy(), row, background)
    second = attribute_lime(_LinearDummy(), row, background)

    assert [(f.name, f.contribution) for f in first] == [(f.name, f.contribution) for f in second]


def test_lime_keeps_only_positive_contributions_sorted() -> None:
    """LIME 与 SHAP 共用排序口径：只保留正贡献，且按贡献度降序。"""
    pytest.importorskip("numpy")
    row = _background(rows=1)[0]

    factors = attribute_lime(_LinearDummy(), row, _background(), top_k=DIMS)

    assert factors
    contributions = [factor.contribution for factor in factors]
    assert all(contribution > 0 for contribution in contributions)
    assert contributions == sorted(contributions, reverse=True)
    for factor in factors:
        assert factor.value == row[list(FEATURE_NAMES).index(factor.name)]


def test_lime_rejects_missing_background() -> None:
    """没有背景样本就无法构造扰动分布，必须报错。"""
    with pytest.raises(ValueError, match="LIME 归因需要背景样本"):
        attribute_lime(_LinearDummy(), [0.0] * DIMS, [])


def test_lime_rejects_dimension_mismatch() -> None:
    """背景样本的列数与待解释样本不一致时报错，而不是静默错配。"""
    with pytest.raises(ValueError, match="不一致"):
        attribute_lime(_LinearDummy(), [0.0] * DIMS, [[0.0] * 3])


# ------------------------------------------------------- 方法切换与统一结构


def test_explain_switches_between_methods_with_same_structure() -> None:
    """两种方法的返回字段集合完全一致（验收：两种结果统一结构）。"""
    pytest.importorskip("numpy")
    pytest.importorskip("shap")
    pytest.importorskip("sklearn")

    from app.offline.classic_models import CLASSIC_MODELS

    numpy = pytest.importorskip("numpy")
    rng = numpy.random.default_rng(20261109)
    features = rng.normal(size=(60, DIMS))
    labels = (features[:, 0] + features[:, 2] > 0).astype(int).tolist()
    model = CLASSIC_MODELS["logistic"]()
    model.fit(features.tolist(), labels)
    background = features[:20].tolist()
    row = features[0].tolist()

    shap_result = explain(model, row, background, method="shap", nsamples=100)
    lime_result = explain(model, row, background, method="lime")

    assert shap_result and lime_result
    assert set(shap_result[0]) == set(lime_result[0])
    assert all(isinstance(item["contribution"], float) for item in lime_result)


def test_explain_defaults_to_shap() -> None:
    """不传 method 时按 SHAP 计算，与显式 method="shap" 结果一致。"""
    numpy = pytest.importorskip("numpy")
    pytest.importorskip("shap")

    background = _background()
    row = background[0]

    # KernelExplainer 的 coalition 采样不固定种子，两次调用要显式对齐才能比较数值
    numpy.random.seed(20261109)
    default = explain(_LinearDummy(), row, background, nsamples=80)
    numpy.random.seed(20261109)
    explicit = explain(_LinearDummy(), row, background, method="shap", nsamples=80)

    assert default == explicit


def test_explain_rejects_unknown_method() -> None:
    """非法方法名报错，而不是悄悄退回某个默认实现。"""
    with pytest.raises(ValueError, match="不支持的 XAI 方法"):
        explain(_LinearDummy(), [0.0] * DIMS, [[0.0] * DIMS], method="anchor")


# ------------------------------------------------------- 语义维度合并与旧口径


def test_semantic_dimensions_merge_into_single_factor() -> None:
    """768 维语义并入一项，输出中不出现 `s583` 这类单维列名。"""
    factors = [
        RiskFactor(name, float(index), 0.4 - index * 0.001)
        for index, name in enumerate(FEATURE_NAMES)
    ]
    factors += [RiskFactor(f"s{index}", 0.5, 0.2 / (index + 1)) for index in range(768)]

    result = build_top_factors(factors, top_k=len(factors))

    features = [item["feature"] for item in result]
    assert not any(is_semantic_feature(name) for name in features)
    assert "语义特征（768 维合计）" in features
    merged = next(item for item in result if item["feature"] == "语义特征（768 维合计）")
    assert merged["value"] == 768


def test_legacy_cached_factors_are_detected() -> None:
    """逐维语义列名视为旧口径，合并后的口径不算旧。"""
    raw = [{"feature": "s583", "value": 0.1, "contribution": 0.4}]
    assert has_raw_semantic_dimensions(raw)

    merged = [
        {
            "feature": "语义特征（768 维合计）",
            "value": 768,
            "contribution": 0.4,
        }
    ]
    assert not has_raw_semantic_dimensions(merged)


def test_attribution_method_enum_values_match_api_contract() -> None:
    """接口的 method 取值与枚举一致。"""
    assert {method.value for method in AttributionMethod} == {"shap", "lime"}
