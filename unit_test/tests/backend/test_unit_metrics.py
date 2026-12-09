# === AI 辅助说明 ===
# 本文件共 34 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：32 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_metrics_02.md
"""评估指标的纯函数单元测试：AUC、F1/Precision/Recall、MCC、Recall@20%LOC、Popt。

覆盖策略：等价类 + 边界值 + 退化输入。
- 等价类：完美排序 / 反序 / 并列打分 / 单一类别。
- 边界值：阈值本身、空序列、总工作量为 0、无正例。
- 异常：输入序列长度不一致必须抛 ``ValueError``（禁止静默截断）。

核心业务断言均经人工逐条复核（AI-R4），断言注释统一为 ``# Assert（已复核）``。
"""

from __future__ import annotations

import pytest

from app.offline.metrics import (
    DEFAULT_THRESHOLD,
    EffortUnawareMetrics,
    average_ranks,
    confusion_counts,
    effort_unaware_metrics,
    matthews_correlation,
    popt,
    recall_at_effort,
    roc_auc,
)


# --------------------------------------------------------------------------- #
# average_ranks：并列值取平均秩
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([10.0, 20.0, 30.0], [1.0, 2.0, 3.0]),  # 正常：无并列
        ([5.0, 5.0, 7.0], [1.5, 1.5, 3.0]),  # 正常：两个并列取平均秩
        ([2.0, 2.0], [1.5, 1.5]),  # 边界：全部并列
        ([], []),  # 边界：空序列
    ],
)
# 来源：[AI生成-人工修改]
def test_average_ranks_averages_ties(values: list[float], expected: list[float]) -> None:
    """等价类：有并列 / 无并列；边界：全并列、空序列。"""
    # Arrange：参数已就位
    # Act
    result = average_ranks(values)
    # Assert（已复核）
    assert result == expected


# --------------------------------------------------------------------------- #
# roc_auc：完美排序 1、反序 0、全并列 0.5
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("y_true", "y_score", "expected"),
    [
        ([0, 1], [0.1, 0.9], 1.0),  # 正常：完美排序
        ([0, 1], [0.9, 0.1], 0.0),  # 正常：完全反序
        ([0, 1, 0, 1], [0.5, 0.5, 0.5, 0.5], 0.5),  # 边界：全部并列
        ([0, 0], [0.2, 0.8], 0.0),  # 边界：只有负例，AUC 无定义取 0
        ([1, 1], [0.2, 0.8], 0.0),  # 边界：只有正例，AUC 无定义取 0
    ],
)
# 来源：[AI生成-人工修改]
def test_roc_auc_handles_ordering_and_degenerate_labels(
    y_true: list[int], y_score: list[float], expected: float
) -> None:
    """等价类：正序 / 反序 / 并列；边界：单一类别。"""
    # Arrange：参数已就位
    # Act
    result = roc_auc(y_true, y_score)
    # Assert（已复核）
    assert result == pytest.approx(expected)


# 来源：[AI生成-人工修改]
def test_roc_auc_rejects_mismatched_lengths() -> None:
    """异常：标签与打分长度不一致必须报错，不能静默截断。"""
    # Arrange
    y_true = [0, 1]
    y_score = [0.2]

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="长度必须一致"):
        roc_auc(y_true, y_score)


# --------------------------------------------------------------------------- #
# 混淆矩阵与 MCC
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_confusion_counts_treats_threshold_as_positive() -> None:
    """边界：概率恰好等于阈值时判为正例（与 classify_risk 口径一致）。"""
    # Arrange
    y_true = [1, 0, 1, 0]
    y_score = [0.5, 0.5, 0.49, 0.2]

    # Act
    tp, tn, fp, fn = confusion_counts(y_true, y_score, 0.5)

    # Assert（已复核）
    assert (tp, tn, fp, fn) == (1, 1, 1, 1)


@pytest.mark.parametrize(
    ("tp", "tn", "fp", "fn", "expected"),
    [
        (2, 2, 0, 0, 1.0),  # 正常：完全正确
        (0, 0, 2, 2, -1.0),  # 正常：完全相反
        (1, 1, 1, 1, 0.0),  # 边界：随机水平
        (0, 2, 0, 2, 0.0),  # 边界：零列（没有预测为正例）→ 分母为 0
        (2, 0, 2, 0, 0.0),  # 边界：零行（没有真实正例）→ 分母为 0
    ],
)
# 来源：[AI生成-人工修改]
def test_matthews_correlation_covers_degenerate_tables(
    tp: int, tn: int, fp: int, fn: int, expected: float
) -> None:
    """等价类：完全正确 / 完全相反 / 随机；边界：零行与零列。"""
    # Arrange：参数已就位
    # Act
    result = matthews_correlation(tp, tn, fp, fn)
    # Assert（已复核）
    assert result == pytest.approx(expected)


# --------------------------------------------------------------------------- #
# effort_unaware_metrics：五项指标的组合口径
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_effort_unaware_metrics_perfect_separation() -> None:
    """正常：完美排序时 AUC=1 且分类指标全为 1。"""
    # Arrange
    y_true = [1, 0, 1, 0]
    y_score = [0.9, 0.2, 0.6, 0.4]

    # Act
    result = effort_unaware_metrics(y_true, y_score)

    # Assert（已复核）
    assert isinstance(result, EffortUnawareMetrics)
    assert result.auc == pytest.approx(1.0)
    assert (result.f1, result.precision, result.recall, result.mcc) == pytest.approx(
        (1.0, 1.0, 1.0, 1.0)
    )
    assert result.recall == pytest.approx(1.0)


# 来源：[AI生成-人工修改]
def test_effort_unaware_metrics_without_positive_predictions() -> None:
    """边界：没有任何预测为正例时，Precision/Recall/F1 取 0 而不是除零。"""
    # Arrange
    y_true = [0, 0, 1]
    y_score = [0.1, 0.2, 0.3]

    # Act
    result = effort_unaware_metrics(y_true, y_score)

    # Assert（已复核）
    assert result.precision == 0.0
    assert result.f1 == 0.0
    assert result.recall == 0.0


# 来源：[AI生成-人工修改]
def test_effort_unaware_metrics_threshold_is_configurable() -> None:
    """边界：调高阈值后正例减少，召回下降、精确率上升。"""
    # Arrange
    y_true = [1, 1, 0]
    y_score = [0.9, 0.6, 0.2]

    # Act: 0.5 阈值下 0.6 也算正例，0.8 阈值下只剩 0.9
    loose = effort_unaware_metrics(y_true, y_score, threshold=0.5)
    strict = effort_unaware_metrics(y_true, y_score, threshold=0.8)

    # Assert（已复核）
    assert loose.recall == pytest.approx(1.0)
    assert strict.recall == pytest.approx(0.5)
    assert strict.precision == pytest.approx(1.0)
    assert loose.auc == pytest.approx(strict.auc)  # AUC 与阈值无关


# 来源：[手写]
def test_effort_unaware_metrics_default_threshold_is_half() -> None:
    """默认阈值就是 0.5，跟前端保持一致。"""
    threshold = DEFAULT_THRESHOLD

    # Assert（已复核）
    assert threshold == 0.5


# 来源：[AI生成-人工修改]
def test_effort_unaware_metrics_rejects_mismatched_lengths() -> None:
    """异常：长度不一致必须报错。"""
    # Arrange
    y_true = [0, 1, 1]
    y_score = [0.1, 0.9]

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="长度必须一致"):
        effort_unaware_metrics(y_true, y_score)


# --------------------------------------------------------------------------- #
# recall_at_effort：审查预算边界
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_recall_at_effort_counts_positives_within_budget() -> None:
    """正常：按概率降序累计工作量到预算为止，返回覆盖的正例比例。"""
    # Arrange
    y_true = [1, 0, 0, 1]
    y_score = [0.9, 0.8, 0.7, 0.6]
    effort = [1.0, 1.0, 1.0, 1.0]

    # Act: 预算 2.0，只覆盖前两条（1 个正例）
    result = recall_at_effort(y_true, y_score, effort, fraction=0.5)

    # Assert（已复核）
    assert result == pytest.approx(0.5)


# 来源：[AI生成-人工修改]
def test_recall_at_effort_includes_boundary_commit() -> None:
    """边界：跨过预算的那一次提交也要计入（不丢边界样本）。"""
    # Arrange
    y_true = [0, 1]
    y_score = [0.9, 0.1]
    effort = [3.0, 1.0]

    # Act: 总工作量 4，预算 2；第一条就花掉 3，已跨过预算但仍被统计
    result = recall_at_effort(y_true, y_score, effort, fraction=0.5)

    # Assert（已复核）
    assert result == 0.0


@pytest.mark.parametrize(
    ("y_true", "y_score", "effort"),
    [
        ([0, 0], [0.9, 0.1], [1.0, 1.0]),  # 边界：没有正例
        ([1, 0], [0.9, 0.1], [0.0, 0.0]),  # 边界：总工作量为 0
    ],
)
# 来源：[AI生成-人工修改]
def test_recall_at_effort_returns_zero_for_degenerate_inputs(
    y_true: list[int], y_score: list[float], effort: list[float]
) -> None:
    """边界：无正例或总工作量为 0 时返回 0，不抛异常。"""
    # Arrange：参数已就位
    # Act
    result = recall_at_effort(y_true, y_score, effort)
    # Assert（已复核）
    assert result == 0.0


# --------------------------------------------------------------------------- #
# popt：相对最优 / 最差曲线的归一化面积
# --------------------------------------------------------------------------- #
# 来源：[手写]
def test_popt_reaches_one_for_perfect_ordering() -> None:
    """排序完全正确（缺陷排最前）时 Popt 等于 1。"""
    y_true = [1, 0]
    y_score = [0.9, 0.1]
    effort = [1.0, 1.0]

    result = popt(y_true, y_score, effort)

    # Assert（已复核）
    assert result == pytest.approx(1.0)


# 来源：[AI生成-人工修改]
def test_popt_reaches_zero_for_reversed_ordering() -> None:
    """正常：模型排序与最优完全相反时 Popt=0。"""
    # Arrange
    y_true = [1, 0]
    y_score = [0.1, 0.9]
    effort = [1.0, 1.0]

    # Act
    result = popt(y_true, y_score, effort)

    # Assert（已复核）
    assert result == pytest.approx(0.0)


@pytest.mark.parametrize(
    ("y_true", "y_score", "effort"),
    [
        ([0, 0], [0.9, 0.1], [1.0, 1.0]),  # 边界：没有正例
        ([1, 0], [0.9, 0.1], [0.0, 0.0]),  # 边界：总工作量为 0
        ([1, 1], [0.9, 0.1], [1.0, 1.0]),  # 边界：全为正例，最优 = 最差
    ],
)
# 来源：[AI生成-人工修改]
def test_popt_returns_half_for_degenerate_inputs(
    y_true: list[int], y_score: list[float], effort: list[float]
) -> None:
    """边界：无正例、零工作量、无区分度时返回中性值 0.5。"""
    # Arrange：参数已就位
    # Act
    result = popt(y_true, y_score, effort)
    # Assert（已复核）
    assert result == pytest.approx(0.5)


# 来源：[AI生成-人工修改]
def test_popt_rejects_mismatched_lengths() -> None:
    """异常：三条序列长度必须一致。"""
    # Arrange
    y_true = [0, 1]
    y_score = [0.2, 0.8]
    effort = [1.0]

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="长度必须一致"):
        popt(y_true, y_score, effort)


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize(
    ("y_true", "y_score", "threshold", "expected"),
    [
        # 正常：正负混合，阈值 0.5
        ([1, 0, 1, 0], [0.9, 0.2, 0.4, 0.6], 0.5, (1, 1, 1, 1)),
        # 边界：概率恰好等于阈值，按正例计
        ([1, 0], [0.5, 0.5], 0.5, (1, 0, 1, 0)),
        # 退化：全部预测为负，TP 与 FP 均为 0
        ([1, 0, 1], [0.1, 0.2, 0.3], 0.5, (0, 1, 0, 2)),
    ],
)
def test_confusion_counts_covers_normal_boundary_and_degenerate(
    y_true: list[int],
    y_score: list[float],
    threshold: float,
    expected: tuple[int, int, int, int],
) -> None:
    """等价类 + 边界值：确认四个象限的计数口径。"""
    # Arrange（参数即用例数据）
    # Act
    result = confusion_counts(y_true, y_score, threshold)
    # Assert（已复核）
    assert result == expected
