"""风险归因与自然语言说明（任务 6.2 / 6.3）。

用 SHAP 对单次预测做特征贡献度分解（design D6），取贡献最大的若干项作为
top 风险因素，并模板化为评审员可读的中文说明，最终写入 ``prediction.top_factors``。

口径：

- **模型无关**：统一走 ``shap.KernelExplainer``，8 种模型共用同一条路径（D6）。
  KernelExplainer 是近似算法且较慢，但换来「一套代码解释所有模型」；
- **贡献度带符号**：只有推高风险（贡献度为正）的特征才算「风险因素」，按贡献度
  降序取前 ``top_k`` 项。贡献为负的特征是降低风险的因素，不列入风险因素；
- **不臆造因素**：没有正贡献时归因结果为空，由自然语言环节给出兜底说明
  （规格：不得向用户返回空列表）。

依赖分层：SHAP / numpy 只在 :func:`attribute` 内按需导入；排序、措辞与兜底
都是纯函数，因此本模块在只装 ``.[dev]`` 的环境（CI 即如此）也能导入与测试。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.models.feature_vector import FEATURE_NAMES, feature_label, resolve_feature_column
from app.offline.models import DefectModel, require


class AttributionMethod(StrEnum):
    """可切换的 XAI 归因方法（对应接口的 ``method`` 查询参数）。"""

    SHAP = "shap"
    LIME = "lime"


TOP_FACTORS = 5
"""默认保留的风险因素条数（《产品设计文档》「取贡献最大的 3–7 项」的中间值）。"""

ZERO_TOLERANCE = 1e-9
"""贡献度视为「零」的容差；低于此值不计入风险因素。"""

FALLBACK_DESCRIPTION = "本次预测未识别出显著的风险因素，风险判断主要来自模型对整体特征的评估。"
"""全部贡献度均不为正时的兜底说明（对应规格「特征贡献度全部为零」场景）。"""

FALLBACK_FACTOR: Mapping[str, Any] = {
    "feature": "整体评估",
    "value": None,
    "contribution": 0.0,
    "description": FALLBACK_DESCRIPTION,
}

#: 各特征「取值偏大」时的中文措辞；取值为正贡献时的解释片段。
#: 只收录方向明确的特征——方向模糊的（如经验类）走默认措辞，避免给出错误归因。
FEATURE_PHRASES: dict[str, str] = {
    "f1_ns": "涉及子系统较多，改动面较广",
    "f2_nd": "涉及目录较多，改动面较广",
    "f3_nf": "修改文件数偏多，改动范围偏大",
    "f4_entropy": "改动在文件间分布较分散",
    "f5_la": "新增代码行数偏多",
    "f6_ld": "删除代码行数偏多",
    "f7_lt": "被修改文件规模较大",
    "f9_ndev": "涉及的历史开发者较多",
    "f10_age": "被修改文件长期未变更",
    "f14_nuc": "被修改文件历史上变更频繁",
}

DEFAULT_PHRASE = "该特征取值推高了预测"

LIME_NUM_SAMPLES = 1000
"""LIME 每次归因生成的扰动样本数；样本越多代理越稳，1000 条在 782 维上约 1 次批量预测。"""

LIME_KERNEL_WIDTH = 0.75
"""指数核宽度系数：``σ = 0.75·√d``，与 LIME 原始论文的取值一致。"""

LIME_RIDGE = 1e-4
"""岭回归正则强度：防止高度相关的语义维度让代理线性系统病态。"""

LIME_SEED = 20261109
"""固定随机种子：同一输入重复请求必须得到同一组贡献度，否则前端每次刷新图形都会跳。"""


def _lime_split(mask: Any, row: Any, background: Any, rng: Any) -> Any:
    """``mask`` 为 1 的位置保留原值，为 0 的位置替换为该特征在背景样本中的随机取值。"""
    numpy = require("numpy")
    # 逐元素独立取背景样本：indices[i, j] 决定第 i 条扰动样本第 j 维的替换值
    indices = rng.integers(0, len(background), size=mask.shape)
    replacement = background[indices, numpy.arange(mask.shape[1])]
    return mask * row + (1.0 - mask) * replacement


def attribute_lime(
    model: DefectModel,
    features: Sequence[float],
    background: Sequence[Sequence[float]],
    *,
    feature_names: Sequence[str] = FEATURE_NAMES,
    top_k: int = TOP_FACTORS,
    num_samples: int = LIME_NUM_SAMPLES,
    seed: int = LIME_SEED,
    history: Sequence[float] | None = None,
) -> list[RiskFactor]:
    """用 LIME（局部加权线性代理）计算单次预测的特征贡献度。

    不依赖 ``lime`` 包：LIME 的原始定义就是「局部扰动 + 加权线性回归」，这里用既有的
    numpy 直接实现（见本变更 design.md D4）：

    1. 对每个特征以 p=0.5 决定保留原值还是从背景样本采样，得到二进制掩码；
    2. 合成样本交给模型，取正类概率作为被解释的目标；
    3. 以「被扰动的特征数」为距离，指数核加权；
    4. 在标准化空间做加权岭回归，再把系数换算回概率单位，量纲与 SHAP 一致。
    """
    _check_inputs(features, background, feature_names, AttributionMethod.LIME)

    numpy = require("numpy")
    background_array = numpy.asarray(background, dtype=float)
    row = numpy.asarray(features, dtype=float)
    if background_array.ndim != 2 or background_array.shape[1] != row.shape[0]:
        raise ValueError(
            f"背景样本维度（{background_array.shape}）与特征维度（{row.shape[0]}）不一致"
        )

    mean = background_array.mean(axis=0)
    std = background_array.std(axis=0)
    std[std < 1e-12] = 1.0
    standardized = (row - mean) / std

    rng = numpy.random.default_rng(seed)
    mask = rng.integers(0, 2, size=(num_samples, row.shape[0])).astype(float)
    synthetic = _lime_split(mask, row, background_array, rng)

    if history is None:
        raw_probabilities = model.predict_proba(synthetic.tolist())
    else:
        history_rows = [list(history) for _ in range(len(synthetic))]
        raw_probabilities = model.predict_proba(synthetic.tolist(), history=history_rows)
    probabilities = numpy.asarray(raw_probabilities, dtype=float)
    # 距离 = 被扰动（换成背景值）的特征数；原论文用二进制掩码的欧氏距离
    distances = numpy.sqrt(((1.0 - mask) ** 2).sum(axis=1))
    weights = numpy.exp(-(distances**2) / (LIME_KERNEL_WIDTH * numpy.sqrt(row.shape[0])) ** 2)

    # 加权岭回归：在标准化空间拟合 p(z) ≈ wᵀz，再换算回概率单位
    design = (mask * standardized) * numpy.sqrt(weights)[:, None]
    target = probabilities * numpy.sqrt(weights)
    ridge = numpy.sqrt(LIME_RIDGE) * numpy.eye(row.shape[0])
    coefficients = numpy.linalg.lstsq(
        numpy.vstack([design, ridge]),
        numpy.concatenate([target, numpy.zeros(row.shape[0])]),
        rcond=None,
    )[0]
    contributions = coefficients * standardized

    return rank_factors(contributions, features, feature_names=feature_names, top_k=top_k)


@dataclass(frozen=True)
class RiskFactor:
    """一项风险因素：特征、取值与它对本次预测的贡献度。"""

    name: str
    """``feature_vector`` 的列名，如 ``f3_nf``。"""

    value: float
    contribution: float

    @property
    def label(self) -> str:
        """中文标签，如「NF 修改文件数」。"""
        return feature_label(self.name)

    def as_dict(self) -> dict[str, Any]:
        """转成 ``prediction.top_factors`` 的存储结构。"""
        return {
            "feature": self.label,
            "value": self.value,
            "contribution": self.contribution,
            "description": describe_factor(self),
        }


def _format_value(value: float) -> str:
    """整数不带小数点，其余保留两位，便于说明文本阅读。"""
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}"


def describe_factor(factor: RiskFactor) -> str:
    """把单个风险因素模板化为中文说明。"""
    column = resolve_feature_column(factor.name) or factor.name
    phrase = FEATURE_PHRASES.get(column, DEFAULT_PHRASE)
    return f"{factor.label} = {_format_value(factor.value)}，{phrase}，风险上升"


def rank_factors(
    contributions: Sequence[float],
    features: Sequence[float],
    *,
    feature_names: Sequence[str] = FEATURE_NAMES,
    top_k: int = TOP_FACTORS,
) -> list[RiskFactor]:
    """把贡献度与特征值配对，筛出正贡献并降序取前 `top_k` 项。

    纯函数：不依赖 SHAP，便于单独验证排序与取值口径。
    """
    if not len(contributions) == len(features) == len(feature_names):
        raise ValueError(
            "贡献度、特征值与特征名的长度必须一致："
            f"{len(contributions)} / {len(features)} / {len(feature_names)}"
        )

    factors = [
        RiskFactor(name=name, value=float(features[index]), contribution=float(value))
        for index, (name, value) in enumerate(zip(feature_names, contributions, strict=True))
        if float(value) > ZERO_TOLERANCE
    ]
    factors.sort(key=lambda factor: factor.contribution, reverse=True)
    return factors[:top_k]


def _check_inputs(
    features: Sequence[float],
    background: Sequence[Sequence[float]],
    feature_names: Sequence[str],
    method: str,
) -> None:
    """两种归因方法共用的入参校验。

    只用纯 Python 检查，不导入 numpy：维度不匹配这类调用错误应当在加载可选依赖
    之前就暴露出来，否则只装 ``.[dev]`` 的环境（CI 即如此）会得到「缺少 numpy」
    这种与真实问题无关的报错。
    """
    if len(features) != len(feature_names):
        raise ValueError(f"特征维度（{len(features)}）与特征名（{len(feature_names)}）不一致")
    if not background:
        raise ValueError(f"{method.upper()} 归因需要背景样本，用于估计基准值")
    first = next(iter(background))
    if len(first) != len(features):
        raise ValueError(f"背景样本维度（{len(first)}）与特征维度（{len(features)}）不一致")


def attribute(
    model: DefectModel,
    features: Sequence[float],
    background: Sequence[Sequence[float]],
    *,
    feature_names: Sequence[str] = FEATURE_NAMES,
    top_k: int = TOP_FACTORS,
    nsamples: int | str = "auto",
    history: Sequence[float] | None = None,
) -> list[RiskFactor]:
    """用 SHAP 计算单次预测的特征贡献度，返回贡献最大的若干项。

    `background` 是用于估计基准值的背景样本（通常取训练集的一个子集）；
    没有背景样本就无法定义「相对于什么而言的贡献」，因此缺失时直接报错。
    """
    _check_inputs(features, background, feature_names, AttributionMethod.SHAP)

    numpy = require("numpy")
    shap = require("shap")

    if history is None:

        def predict_probabilities(rows):
            return numpy.asarray(model.predict_proba(rows))
    else:
        history_row = list(history)

        def predict_probabilities(rows):
            rows_history = [history_row for _ in range(len(rows))]
            return numpy.asarray(model.predict_proba(rows, history=rows_history))

    explainer = shap.KernelExplainer(
        predict_probabilities,
        numpy.asarray(background, dtype=float),
    )
    values = explainer.shap_values(
        numpy.asarray([features], dtype=float),
        nsamples=nsamples,
        silent=True,
    )

    array = numpy.asarray(values)
    if array.ndim == 2:
        array = array[0]
    return rank_factors(
        array.reshape(-1),
        features,
        feature_names=feature_names,
        top_k=top_k,
    )


SEMANTIC_FACTOR_LABEL = "语义特征（768 维合计）"
"""语义维度合并后展示的名称：单个 ``s583`` 没有业务含义，合起来才有。"""


def is_semantic_feature(feature: str) -> bool:
    """语义向量各维的列名形如 ``s583``。"""
    return len(feature) > 1 and feature[0] == "s" and feature[1:].isdigit()


def has_raw_semantic_dimensions(factors: Sequence[Mapping[str, Any]]) -> bool:
    """判断一组已落库的风险因素是否是「逐维语义」的旧口径。

    旧版本未合并语义维度时，``top_factors`` 里会出现 ``s583`` 这类条目；
    识别到它们即可判定缓存过期，应按合并后的口径重算。
    """
    return any(is_semantic_feature(str(item.get("feature", ""))) for item in factors)


def build_top_factors(
    factors: Sequence[RiskFactor],
    *,
    top_k: int = TOP_FACTORS,
) -> list[dict[str, Any]]:
    """把风险因素转成存储结构：14 个专家特征各自保留，语义维度合并成一项。

    对应规格「给出各 Kamei 特征的贡献度」——语义维度不属于 Kamei 特征，
    且单维没有业务含义，因此只作为一项汇总展示。
    """
    if not factors:
        return [dict(FALLBACK_FACTOR)]

    experts = [factor for factor in factors if not is_semantic_feature(factor.name)]
    semantic = [factor for factor in factors if is_semantic_feature(factor.name)]

    items = [factor.as_dict() for factor in experts]
    if semantic:
        total = sum(factor.contribution for factor in semantic)
        items.append(
            {
                "feature": SEMANTIC_FACTOR_LABEL,
                "value": len(semantic),
                "contribution": total,
                "description": f"代码语义向量 {len(semantic)} 个维度合计贡献 {total:+.4f}",
            }
        )

    items.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return items[:top_k]


def explain(
    model: DefectModel,
    features: Sequence[float],
    background: Sequence[Sequence[float]],
    *,
    feature_names: Sequence[str] = FEATURE_NAMES,
    top_k: int = TOP_FACTORS,
    method: str = AttributionMethod.SHAP,
    nsamples: int | str = "auto",
    num_samples: int = LIME_NUM_SAMPLES,
    history: Sequence[float] | None = None,
) -> list[dict[str, Any]]:
    """归因 + 自然语言化：产出可直接写入 ``prediction.attributions`` 的结构。

    ``method`` 决定用哪种 XAI 方法；两种方法的产出都经过同一条
    :func:`rank_factors` → :func:`build_top_factors` 链路，因此结构逐字段一致。
    """
    # 先拿到全部维度：若只取前 5 名，语义维度会把 14 个专家特征全部挤掉
    full_k = len(feature_names)
    if method == AttributionMethod.SHAP:
        factors = attribute(
            model,
            features,
            background,
            feature_names=feature_names,
            top_k=full_k,
            nsamples=nsamples,
            history=history,
        )
    elif method == AttributionMethod.LIME:
        factors = attribute_lime(
            model,
            features,
            background,
            feature_names=feature_names,
            top_k=full_k,
            num_samples=num_samples,
            history=history,
        )
    else:
        supported = "、".join(item.value for item in AttributionMethod)
        raise ValueError(f"不支持的 XAI 方法：{method}（可选：{supported}）")
    return build_top_factors(factors, top_k=top_k)
