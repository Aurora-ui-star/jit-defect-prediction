"""行级可疑度定位（任务 7.13）。

把 ``prediction.top_factors`` 的特征级贡献度分摊到提交的变更行上（design D14）：

- ``LA 新增代码行数`` 是唯一直接对应「行数量」的特征，其贡献度在所有新增行上均分；
- 其余特征都是文件/提交级（NF、Entropy、LD、LT、AGE、NUC 等），先按文件均分，
  再在该文件的新增行内均分；
- 行集合严格取自 ``commit.changed_lines``，不臆造行号；
- 没有正贡献、没有归因数据或没有变更行记录时返回 ``available=False`` 与明确原因，
  不给无依据的行级评分（规格「提交缺少归因数据」）。

本能力是**提示性排序**，不是「该行存在缺陷」的判定；响应中必须带该说明。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.commit import Commit
from app.models.feature_vector import FEATURE_LABELS, feature_label, resolve_feature_column
from app.models.prediction import Prediction, RiskLevel

#: 反查：中文标签 -> 特征字段名（``top_factors`` 存的是标签）。
LABEL_TO_NAME: dict[str, str] = {label: name for name, label in FEATURE_LABELS.items()}

#: 直接对应「行数量」的特征，贡献度在所有新增行上均分；其余按文件分摊。
LINE_SCOPED = {"f5_la"}

#: 行可疑度分级阈值（归一化到 0~1 之后），与风险等级体例一致。
HIGH_THRESHOLD = 0.66
MEDIUM_THRESHOLD = 0.33

NOTE = "可疑度由风险归因分摊得到，仅作评审优先级提示，不代表该行存在缺陷。"

#: 行级理由按主要贡献特征生成，避免只给分数不给依据。
LINE_REASONS: dict[str, str] = {
    "f5_la": "该行所在改动新增代码量较大，建议优先核对边界与异常路径。",
    "f6_ld": "该行关联大量删除后的替代逻辑，注意调用方兼容性。",
    "f1_ns": "该行属于跨子系统改动，建议结合同批文件一起复核。",
    "f2_nd": "该行属于跨目录改动，建议确认模块边界与配置影响。",
    "f3_nf": "该行属于多文件改动的一部分，建议检查同批修改的一致性。",
    "f4_entropy": "该行所在提交的改动较分散，建议结合上下文复核。",
    "f7_lt": "该行所在文件规模较大，建议重点检查边界条件。",
    "f9_ndev": "该行涉及多人历史修改，建议核对接口契约。",
    "f10_age": "该行所在文件长期未变更，改动风险较高。",
    "f14_nuc": "该行所在文件历史变更频繁，建议检查与近期改动的冲突。",
}


@dataclass(frozen=True)
class LineRisk:
    """一条变更行的可疑度。"""

    file: str
    line: int
    score: float
    level: str
    reason: str


@dataclass(frozen=True)
class Localization:
    """一次行级定位的结果；不可用时只带原因，不带行。"""

    available: bool
    lines: list[LineRisk]
    reason: str | None = None


def level_of(score: float) -> str:
    """把 0~1 的可疑度映射为高 / 中 / 低；边界值归入较高等级。"""
    if score >= HIGH_THRESHOLD:
        return RiskLevel.HIGH.value
    if score >= MEDIUM_THRESHOLD:
        return RiskLevel.MEDIUM.value
    return RiskLevel.LOW.value


def _positive_factors(top_factors: Any) -> list[tuple[str, float]]:
    """把 ``top_factors`` 转成 (特征字段名, 正贡献) 列表；无法识别的标签跳过。"""
    factors: list[tuple[str, float]] = []
    for item in top_factors or []:
        if not isinstance(item, dict):
            continue
        name = resolve_feature_column(str(item.get("feature", "")))
        contribution = float(item.get("contribution") or 0.0)
        if name is None or contribution <= 0:
            continue
        factors.append((name, contribution))
    return factors


def _file_lines(changed_lines: dict[str, list[list[int]]] | None) -> dict[str, list[int]]:
    """把「文件 → 行范围」展开成「文件 → 行号列表」，丢弃空范围。"""
    result: dict[str, list[int]] = {}
    for path, spans in (changed_lines or {}).items():
        lines: list[int] = []
        for span in spans or []:
            if not isinstance(span, (list, tuple)) or len(span) != 2:
                continue
            start, count = int(span[0]), int(span[1])
            if count > 0 and start > 0:
                lines.extend(range(start, start + count))
        if lines:
            result[path] = lines
    return result


def localize(commit: Commit, prediction: Prediction | None) -> Localization:
    """计算一次提交的变更行可疑度。

    同一提交、同一预测的数据下结果完全确定：只依赖 ``top_factors`` 与
    ``commit.changed_lines``，不引入随机性或时间因素。
    """
    if prediction is None or not prediction.top_factors:
        return Localization(False, [], "该提交没有可用的风险归因数据，无法给出行级定位")

    factors = _positive_factors(prediction.top_factors)
    if not factors:
        return Localization(False, [], "该提交的风险归因没有可定位的贡献项，无法给出行级定位")

    files = _file_lines(commit.changed_lines)
    if not files:
        return Localization(False, [], "该提交没有记录变更行，请重新分析仓库后重试")

    scores: dict[tuple[str, int], float] = {
        (path, line): 0.0 for path, lines in files.items() for line in lines
    }
    line_factors: dict[tuple[str, int], dict[str, float]] = {key: {} for key in scores}
    total_lines = len(scores)

    for name, contribution in factors:
        if name in LINE_SCOPED:
            per_line = contribution / total_lines
            for key in scores:
                scores[key] += per_line
                line_factors[key][name] = line_factors[key].get(name, 0.0) + per_line
            continue

        per_file = contribution / len(files)
        for path, lines in files.items():
            per_line = per_file / len(lines)
            for line in lines:
                key = (path, line)
                scores[key] += per_line
                line_factors[key][name] = line_factors[key].get(name, 0.0) + per_line

    max_score = max(scores.values())
    if max_score <= 0:
        return Localization(False, [], "该提交的风险归因没有可定位的贡献项，无法给出行级定位")

    ordered = sorted(
        (
            LineRisk(
                file=path,
                line=line,
                score=round(value / max_score, 4),
                level=level_of(value / max_score),
                reason=_line_reason(line_factors[(path, line)]),
            )
            for (path, line), value in scores.items()
        ),
        key=lambda item: (-item.score, item.file, item.line),
    )
    return Localization(True, ordered)


def _line_reason(factors: dict[str, float]) -> str:
    """按贡献最高的特征生成一行可读理由；没有可识别特征时给通用说明。"""
    if not factors:
        return "该行受风险归因影响，建议结合上下文复核。"
    name = max(factors, key=lambda key: (factors[key], key))
    phrase = LINE_REASONS.get(name, "该行受风险归因影响，建议结合上下文复核。")
    return f"主要受「{feature_label(name)}」影响：{phrase}"


__all__ = ["NOTE", "LineRisk", "Localization", "level_of", "localize"]
