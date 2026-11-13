"""模型评估指标：effort-unaware 与 effort-aware 两类。

**effort-unaware**（不考虑审查成本）：AUC、F1、Precision、MCC。
**effort-aware**（固定审查预算下的实用价值）：Recall@20%LOC、Popt。

实现口径与参考文献：

- AUC / F1 / Precision / MCC 按各自的通行定义；AUC 采用 Mann-Whitney U 统计量
  （并列值取平均秩），与 scikit-learn 的 ``roc_auc_score`` 结果一致。
- **Popt** 为 Mende & Koschke (2010) 提出的归一化成本感知指标，由 Kamei 等
  (2013, IEEE TSE 39(6): 757-773) 引入即时缺陷预测领域。定义在 Alberg 图上：
  横轴为归一化的累计工作量（本题取 LOC 变更量），纵轴为归一化的累计缺陷引入数；
  模型曲线按预测概率降序排列，最优曲线按**真实缺陷密度**降序排列，最差曲线取最优
  曲线的逆序。取三条曲线下的面积后 ``Popt = (Area_model - Area_worst) /
  (Area_optimal - Area_worst)``，取值在 [0, 1] 内越大越好。
- **Recall@20%LOC** 为 Kamei 等 (2013) 采用的 effort-aware 指标：按预测概率降序
  累计工作量，累计到总工作量的 20% 时停止，统计已覆盖的缺陷引入提交占全部缺陷
  引入提交的比例，衡量「花 20% 的评审成本能发现多少缺陷」。

本模块只依赖标准库，不引入 numpy / scikit-learn：CI 仅安装 ``.[dev]`` 依赖，
指标层保持零重依赖可在任意环境运行与测试。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

DEFAULT_THRESHOLD = 0.5
"""概率判定为「高风险」的默认阈值；未做阈值调优时取 0.5。"""

LOC_FRACTION = 0.2
"""Recall@20%LOC 的审查预算比例。"""


@dataclass(frozen=True)
class EffortUnawareMetrics:
    """一组 effort-unaware 评估指标。

    ``f1`` / ``precision`` / ``recall`` / ``mcc`` 都依赖判定阈值（默认 0.5），
    ``auc`` 只依赖排序、与阈值无关；因此阈值变更后只需重算前四项。
    """

    auc: float
    f1: float
    precision: float
    recall: float
    mcc: float


def _validate(y_true: Sequence[int], *others: Sequence[float]) -> None:
    """校验各输入序列等长，避免静默截断造成指标失真。"""
    for series in others:
        if len(series) != len(y_true):
            raise ValueError("各输入序列长度必须一致")


def average_ranks(values: Sequence[float]) -> list[float]:
    """返回各元素的平均秩（从 1 开始），并列值取平均秩。"""
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    position = 0
    while position < len(order):
        end = position
        while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
            end += 1
        rank = (position + end) / 2 + 1
        for slot in range(position, end + 1):
            ranks[order[slot]] = rank
        position = end + 1
    return ranks


def roc_auc(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    """AUC（ROC 曲线下面积），并列预测值取平均秩。

    样本中只有单一类别时 AUC 无定义，返回 0.0。
    """
    _validate(y_true, y_score)
    positives = sum(1 for label in y_true if label)
    negatives = len(y_true) - positives
    if positives == 0 or negatives == 0:
        return 0.0

    ranks = average_ranks(y_score)
    rank_sum = sum(rank for rank, label in zip(ranks, y_true, strict=True) if label)
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def matthews_correlation(tp: int, tn: int, fp: int, fn: int) -> float:
    """MCC（马修斯相关系数）；分母为 0（存在零行或零列）时返回 0.0。"""
    denominator = math.sqrt(float((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)))
    if denominator == 0.0:
        return 0.0
    return (tp * tn - fp * fn) / denominator


def confusion_counts(
    y_true: Sequence[int],
    y_score: Sequence[float],
    threshold: float,
) -> tuple[int, int, int, int]:
    """按阈值把概率转成标签，返回 (TP, TN, FP, FN)。"""
    tp = tn = fp = fn = 0
    for label, score in zip(y_true, y_score, strict=True):
        if score >= threshold:
            if label:
                tp += 1
            else:
                fp += 1
        elif label:
            fn += 1
        else:
            tn += 1
    return tp, tn, fp, fn


def effort_unaware_metrics(
    y_true: Sequence[int],
    y_score: Sequence[float],
    *,
    threshold: float = DEFAULT_THRESHOLD,
) -> EffortUnawareMetrics:
    """计算 effort-unaware 指标：AUC、F1、Precision、Recall、MCC。

    F1、Precision 与 Recall 在分母为 0（没有正例预测或样本中没有正例）时取 0.0，
    不报错；MCC 同理。
    """
    _validate(y_true, y_score)
    tp, tn, fp, fn = confusion_counts(y_true, y_score, threshold)

    precision = tp / (tp + fp) if tp + fp > 0 else 0.0
    recall = tp / (tp + fn) if tp + fn > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0

    return EffortUnawareMetrics(
        auc=roc_auc(y_true, y_score),
        f1=f1,
        precision=precision,
        recall=recall,
        mcc=matthews_correlation(tp, tn, fp, fn),
    )


def _rank_by_score_desc(y_score: Sequence[float]) -> list[int]:
    """按预测概率降序排列的下标；并列时保持原有顺序（稳定排序）。"""
    return sorted(range(len(y_score)), key=lambda index: -y_score[index])


def recall_at_effort(
    y_true: Sequence[int],
    y_score: Sequence[float],
    effort: Sequence[float],
    *,
    fraction: float = LOC_FRACTION,
) -> float:
    """Recall@<fraction>effort（默认即 Recall@20%LOC）。

    按预测概率降序累计工作量，达到总工作量 ``fraction`` 比例时停止（包含跨过边界的
    那一次提交），返回已覆盖的缺陷引入提交占比。无正例或总工作量为 0 时返回 0.0。
    """
    _validate(y_true, y_score, effort)
    total_positives = sum(1 for label in y_true if label)
    total_effort = sum(effort)
    if total_positives == 0 or total_effort <= 0:
        return 0.0

    budget = total_effort * fraction
    spent = 0.0
    found = 0
    for index in _rank_by_score_desc(y_score):
        spent += effort[index]
        if y_true[index]:
            found += 1
        if spent >= budget:
            break
    return found / total_positives


def _curve_area(
    order: Sequence[int],
    y_true: Sequence[int],
    effort: Sequence[float],
    total_effort: float,
    total_positives: int,
) -> float:
    """按给定顺序绘制「累计缺陷 / 累计工作量」曲线，以梯形法求面积。"""
    x_previous = 0.0
    y_previous = 0.0
    area = 0.0
    spent = 0.0
    found = 0
    for index in order:
        spent += effort[index]
        found += y_true[index]
        x_current = spent / total_effort
        y_current = found / total_positives
        area += (x_current - x_previous) * (y_current + y_previous) / 2
        x_previous, y_previous = x_current, y_current
    return area


def popt(
    y_true: Sequence[int],
    y_score: Sequence[float],
    effort: Sequence[float],
) -> float:
    """Popt：模型曲线相对最优曲线与最差曲线的归一化面积比（越大越好）。

    无正例、总工作量为 0，或最优与最差曲线面积相等（数据本身不具区分度）时返回 0.5。
    """
    _validate(y_true, y_score, effort)
    total_positives = sum(1 for label in y_true if label)
    total_effort = sum(effort)
    if total_positives == 0 or total_effort <= 0:
        return 0.5

    def density(index: int) -> float:
        """真实缺陷密度，作为「最优排序」的依据。"""
        return y_true[index] / effort[index] if effort[index] > 0 else math.inf

    optimal = sorted(range(len(y_true)), key=lambda index: -density(index))
    worst = list(reversed(optimal))
    model = _rank_by_score_desc(y_score)

    area_optimal = _curve_area(optimal, y_true, effort, total_effort, total_positives)
    area_worst = _curve_area(worst, y_true, effort, total_effort, total_positives)
    area_model = _curve_area(model, y_true, effort, total_effort, total_positives)

    if area_optimal == area_worst:
        return 0.5
    return (area_model - area_worst) / (area_optimal - area_worst)
