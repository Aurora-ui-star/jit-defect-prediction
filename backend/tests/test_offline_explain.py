"""风险归因与自然语言说明测试（任务 6.2 / 6.3）。

- **6.2**：贡献度降序、每项带对应特征值；
- **6.3**：每个因素都有自然语言说明，全部贡献度不为正时给出兜底说明而非空列表。

排序、措辞与兜底都是纯函数，因此这几项在只装 ``.[dev]`` 的环境（CI 即如此）
也能运行；真实 SHAP 归因的集成用例按需跳过。
"""

from __future__ import annotations

import pytest

from app.models.feature_vector import FEATURE_NAMES
from app.models.model_run import ModelType
from app.offline import (
    CLASSIC_MODELS,
    DefectModel,
    RiskFactor,
    attribute,
    build_top_factors,
    describe_factor,
    explain,
    rank_factors,
)

DIMS = 14


class _Dummy(DefectModel):
    """不依赖任何机器学习库的占位模型，用于验证入参校验。"""

    name = "dummy"
    category = "classic"

    def fit(self, features, labels) -> None:
        pass

    def predict_proba(self, features) -> list[float]:
        return [0.5] * len(features)


# ---------------------------------------------------------------------- 6.2 归因排序


def test_rank_factors_sorts_descending_and_keeps_values() -> None:
    """按贡献度降序排列，且每项保留其对应的特征值。"""
    factors = rank_factors(
        [0.05, 0.40, 0.02, 0.30],
        [1.0, 2.0, 3.0, 4.0],
        feature_names=("f1_ns", "f3_nf", "f5_la", "f6_ld"),
    )

    assert [factor.name for factor in factors] == ["f3_nf", "f6_ld", "f1_ns", "f5_la"]
    assert [factor.contribution for factor in factors] == [0.40, 0.30, 0.05, 0.02]
    assert [factor.value for factor in factors] == [2.0, 4.0, 1.0, 3.0]


def test_rank_factors_drops_non_positive_contributions() -> None:
    """贡献为负或为零的特征不算风险因素。"""
    factors = rank_factors(
        [0.3, -0.2, 0.0, -1e-12],
        [1.0, 2.0, 3.0, 4.0],
        feature_names=("f1_ns", "f2_nd", "f3_nf", "f4_entropy"),
    )

    assert [factor.name for factor in factors] == ["f1_ns"]


def test_rank_factors_limits_top_k() -> None:
    """只保留贡献度最高的前 top_k 项。"""
    names = tuple(f"f{index}" for index in range(6))
    factors = rank_factors([0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [1.0] * 6, feature_names=names, top_k=3)

    assert [factor.contribution for factor in factors] == [0.6, 0.5, 0.4]


def test_rank_factors_rejects_length_mismatch() -> None:
    """三个序列等长才能一一对应，否则报错而不是静默错配。"""
    with pytest.raises(ValueError, match="长度必须一致"):
        rank_factors([0.1], [1.0, 2.0])


def test_attribute_rejects_missing_background() -> None:
    """没有背景样本就无法定义贡献度的基准，必须报错。"""
    with pytest.raises(ValueError, match="背景样本"):
        attribute(_Dummy(), [0.0] * DIMS, [])


def test_attribute_rejects_dimension_mismatch() -> None:
    """特征维度与特征名数量不一致时报错。"""
    with pytest.raises(ValueError, match="不一致"):
        attribute(_Dummy(), [0.0] * 3, [[0.0] * 3])


# ---------------------------------------------------------------- 6.3 自然语言说明


def test_build_top_factors_falls_back_when_nothing_to_report() -> None:
    """全部贡献度不为正时给出兜底说明，绝不返回空列表。"""
    result = build_top_factors([])

    assert len(result) == 1
    assert result[0]["feature"] == "整体评估"
    assert result[0]["description"]
    assert "风险因素" in result[0]["description"]


def test_build_top_factors_describes_every_factor() -> None:
    """每个风险因素都带中文说明、特征值与贡献度。"""
    factors = [RiskFactor("f3_nf", 3.0, 0.82), RiskFactor("f6_ld", 46.0, 0.30)]

    result = build_top_factors(factors)

    assert [item["feature"] for item in result] == ["NF 修改文件数", "LD 删除代码行数"]
    assert [item["contribution"] for item in result] == [0.82, 0.30]
    assert [item["value"] for item in result] == [3.0, 46.0]
    assert all(item["description"] for item in result)
    assert "NF 修改文件数 = 3" in result[0]["description"]


def test_describe_factor_formats_integer_values_without_decimals() -> None:
    """整数值不显示小数点，小数保留两位。"""
    assert "= 3，" in describe_factor(RiskFactor("f3_nf", 3.0, 0.5))
    assert "= 0.77，" in describe_factor(RiskFactor("f4_entropy", 0.7712, 0.5))


def test_describe_factor_uses_default_phrase_for_unmapped_feature() -> None:
    """未収录措辞的特征走默认说明，不臆造方向性结论。"""
    description = describe_factor(RiskFactor("f8_fix", 1.0, 0.2))

    assert description.endswith("风险上升")
    assert "FIX" in description


def test_risk_factor_accepts_short_feature_names() -> None:
    """归因链路使用短名时，存储结构仍写完整展示标签。"""
    result = RiskFactor("LA", 321.0, 0.82).as_dict()

    assert result["feature"] == "LA 新增代码行数"
    assert "LA 新增代码行数 = 321" in result["description"]


# ------------------------------------------------------------- 真实 SHAP 的集成验证


def _trained_model():
    """训练一个线性模型，供 SHAP 集成用例使用；缺少依赖时跳过。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    pytest.importorskip("shap", reason='需要机器学习依赖：pip install -e ".[ml]"')
    numpy = pytest.importorskip("numpy", reason='需要机器学习依赖：pip install -e ".[ml]"')

    rng = numpy.random.default_rng(20261023)
    features = rng.normal(size=(60, DIMS))
    labels = (features[:, 0] + features[:, 1] > 0).astype(int).tolist()

    model = CLASSIC_MODELS[ModelType.LOGISTIC.value]()
    model.fit(features.tolist(), labels)
    return model, features


def test_attribute_returns_descending_contributions_with_values() -> None:
    """任务 6.2：真实 SHAP 归因结果降序排列，且每项带对应特征值。"""
    model, features = _trained_model()

    factors = attribute(model, features[0].tolist(), features[:20].tolist(), nsamples=200)

    assert factors
    contributions = [factor.contribution for factor in factors]
    assert contributions == sorted(contributions, reverse=True)
    assert all(contribution > 0 for contribution in contributions)

    names = list(FEATURE_NAMES)
    for factor in factors:
        assert factor.value == features[0][names.index(factor.name)]


def test_explain_produces_storable_top_factors() -> None:
    """explain 的产出可直接写入 prediction.top_factors。"""
    model, features = _trained_model()

    result = explain(model, features[0].tolist(), features[:20].tolist(), nsamples=200)

    assert result
    assert {"feature", "value", "contribution", "description"} <= set(result[0])
    assert all(item["description"] for item in result)
