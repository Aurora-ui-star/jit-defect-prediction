"""离线分析层测试：effort-unaware 与 effort-aware 评估指标的计算口径。

验证方式对应任务 5.3（AUC / F1 / Precision / MCC）与 5.4（Popt / Recall@20%LOC）。

期望值来源：
- effort-unaware 四项在固定样例上逐项手算，并与 scikit-learn 交叉核对一致；
- Popt 与 Recall@20%LOC 按 Mende & Koschke (2010) / Kamei 等 (2013) 的定义手算。
"""

from __future__ import annotations

import pytest

from app.offline import (
    effort_unaware_metrics,
    matthews_correlation,
    popt,
    recall_at_effort,
    roc_auc,
)

TOLERANCE = 1e-9

# 固定样例：8 次提交，3 次引入缺陷
LABELS = [1, 0, 1, 0, 1, 0, 0, 0]
SCORES = [0.9, 0.8, 0.7, 0.6, 0.55, 0.4, 0.3, 0.2]


def test_effort_unaware_matches_hand_computed_values() -> None:
    """TP=3 / FP=2 / FN=0 / TN=3，四项指标与手算一致。"""
    result = effort_unaware_metrics(LABELS, SCORES)

    assert result.precision == pytest.approx(3 / 5, abs=TOLERANCE)
    assert result.recall == pytest.approx(1.0, abs=TOLERANCE)
    assert result.f1 == pytest.approx(0.75, abs=TOLERANCE)
    assert result.mcc == pytest.approx(0.6, abs=TOLERANCE)
    assert result.auc == pytest.approx(0.8, abs=TOLERANCE)


def test_recall_counts_hit_positives() -> None:
    """Recall = TP / (TP + FN)：只命中一半正例时为 0.5，全部命中为 1。"""
    half = effort_unaware_metrics([1, 1, 0], [0.9, 0.2, 0.1])
    full = effort_unaware_metrics([1, 1, 0], [0.9, 0.8, 0.1])

    assert half.recall == pytest.approx(0.5, abs=TOLERANCE)
    assert full.recall == pytest.approx(1.0, abs=TOLERANCE)


def test_no_positives_in_sample_yields_zero_recall() -> None:
    """样本中没有正例时 Recall 取 0.0，不除零报错。"""
    assert effort_unaware_metrics([0, 0], [0.9, 0.1]).recall == 0.0


def test_threshold_boundary_counts_as_positive() -> None:
    """概率恰好等于阈值时按正例处理（>= 判定）。"""
    at_threshold = effort_unaware_metrics([1, 0], [0.5, 0.5])
    just_below = effort_unaware_metrics([1, 0], [0.5, 0.499999])

    assert at_threshold.precision == pytest.approx(0.5, abs=TOLERANCE)
    assert at_threshold.f1 == pytest.approx(2 / 3, abs=TOLERANCE)
    assert just_below.precision == pytest.approx(1.0, abs=TOLERANCE)


def test_threshold_is_configurable() -> None:
    """按业务阈值（如高风险线 0.7）重算指标。"""
    result = effort_unaware_metrics(LABELS, SCORES, threshold=0.7)

    # 仅 0.9 / 0.8 / 0.7 判为正例：TP=2、FP=1
    assert result.precision == pytest.approx(2 / 3, abs=TOLERANCE)


def test_auc_handles_ties_with_average_ranks() -> None:
    """预测值全部并列时 AUC 退化为 0.5；部分并列时取平均秩。"""
    assert roc_auc([1, 0, 1, 0], [0.5, 0.5, 0.5, 0.5]) == pytest.approx(0.5, abs=TOLERANCE)
    # 正例分数 0.5 与 0.2，负例分数 0.5 与 0.9：一对并列取平均秩，一对正例低于负例
    assert roc_auc([1, 1, 0, 0], [0.5, 0.2, 0.5, 0.9]) == pytest.approx(0.125, abs=TOLERANCE)


def test_single_class_yields_zero_auc() -> None:
    """样本中只有单一类别时 AUC 无定义，返回 0.0 而不抛异常。"""
    assert roc_auc([1, 1, 1], [0.9, 0.5, 0.1]) == 0.0
    assert roc_auc([0, 0, 0], [0.9, 0.5, 0.1]) == 0.0


def test_no_positive_prediction_yields_zero_precision_and_f1() -> None:
    """无任何正例预测时 Precision 与 F1 取 0.0，不除零报错。"""
    result = effort_unaware_metrics([1, 1, 0], [0.4, 0.3, 0.2])

    assert result.precision == 0.0
    assert result.f1 == 0.0
    assert result.mcc == 0.0


def test_matthews_correlation_degenerate_cases() -> None:
    """存在零行或零列时 MCC 分母为 0，返回 0.0。"""
    assert matthews_correlation(0, 0, 0, 0) == 0.0
    assert matthews_correlation(3, 0, 0, 0) == 0.0
    assert matthews_correlation(3, 3, 2, 0) == pytest.approx(0.6, abs=TOLERANCE)


def test_recall_at_effort_counts_commit_crossing_the_budget() -> None:
    """累计工作量跨过 20% 预算的那次提交计入已审查范围。"""
    # 总工作量 100，预算 20：检查前两次提交即跨过预算
    labels = [1, 0, 1, 0, 0]
    scores = [0.9, 0.8, 0.7, 0.6, 0.5]
    effort = [5, 50, 5, 40, 50]

    assert recall_at_effort(labels, scores, effort) == pytest.approx(0.5, abs=TOLERANCE)


def test_recall_at_effort_when_top_commit_is_clean() -> None:
    """预算内只覆盖到无缺陷提交时召回为 0.0。"""
    labels = [0, 1, 0, 0, 0]
    scores = [0.9, 0.8, 0.7, 0.6, 0.5]
    effort = [5] * 5

    assert recall_at_effort(labels, scores, effort) == 0.0


def test_recall_at_effort_degenerate_inputs() -> None:
    """无正例或总工作量为 0 时返回 0.0，不报错。"""
    assert recall_at_effort([0, 0, 0], [0.9, 0.5, 0.1], [10, 10, 10]) == 0.0
    assert recall_at_effort([1, 0, 0], [0.9, 0.5, 0.1], [0, 0, 0]) == 0.0


def test_recall_at_effort_fraction_is_configurable() -> None:
    """把预算放宽到 100% 时必然覆盖全部缺陷提交。"""
    labels = [1, 0, 1, 0, 0]
    scores = [0.9, 0.8, 0.7, 0.6, 0.5]
    effort = [5, 50, 5, 40, 50]

    assert recall_at_effort(labels, scores, effort, fraction=1.0) == pytest.approx(
        1.0, abs=TOLERANCE
    )


def test_popt_perfect_and_worst_ordering() -> None:
    """模型排序与最优排序一致得 1.0，与最差排序一致得 0.0。"""
    labels = [1, 0, 0, 0, 0]
    effort = [10] * 5

    assert popt(labels, [0.5, 0.4, 0.3, 0.2, 0.1], effort) == pytest.approx(1.0, abs=TOLERANCE)
    assert popt(labels, [0.1, 0.2, 0.3, 0.4, 0.5], effort) == pytest.approx(0.0, abs=TOLERANCE)


def test_popt_with_uneven_effort() -> None:
    """工作量不均匀时按 Alberg 图面积比计算，值为 5/7。"""
    labels = [1, 0, 0, 1, 0]
    scores = [0.9, 0.8, 0.7, 0.6, 0.5]
    effort = [30, 10, 10, 10, 40]

    assert popt(labels, scores, effort) == pytest.approx(5 / 7, abs=TOLERANCE)


def test_popt_degenerate_inputs_return_neutral() -> None:
    """无正例或总工作量为 0 时无区分度，返回中性值 0.5。"""
    assert popt([0, 0, 0], [0.9, 0.5, 0.1], [10, 10, 10]) == 0.5
    assert popt([1, 0, 0], [0.9, 0.5, 0.1], [0, 0, 0]) == 0.5


def test_popt_identical_defect_density_returns_neutral() -> None:
    """各提交缺陷密度完全相同时最优与最差曲线重合、面积相等，返回中性值 0.5。"""
    labels = [1, 1, 1]
    effort = [10, 10, 10]

    assert popt(labels, [0.9, 0.5, 0.1], effort) == pytest.approx(0.5, abs=TOLERANCE)


def test_mismatched_lengths_are_rejected() -> None:
    """输入序列长度不一致时必须报错，避免静默截断导致指标失真。"""
    with pytest.raises(ValueError, match="长度必须一致"):
        effort_unaware_metrics([1, 0, 1], [0.9, 0.1])

    with pytest.raises(ValueError, match="长度必须一致"):
        popt([1, 0, 1], [0.9, 0.1, 0.2], [1, 2])

    with pytest.raises(ValueError, match="长度必须一致"):
        recall_at_effort([1, 0, 1], [0.9, 0.1, 0.2], [1, 2])


def test_effort_unaware_cross_check_with_scikit_learn() -> None:
    """与 scikit-learn 交叉核对，锁定 AUC 的并列值处理与 MCC 的实现口径。

    指标模块本身不依赖 scikit-learn；未安装机器学习依赖时跳过本项（CI 仅装 ``.[dev]``），
    其余测试仍以手算期望值覆盖。
    """
    sklearn_metrics = pytest.importorskip("sklearn.metrics")

    labels = [1, 0, 1, 0, 1, 0, 0, 0]
    scores = [0.9, 0.8, 0.7, 0.6, 0.55, 0.4, 0.3, 0.2]
    predicted = [1 if score >= 0.5 else 0 for score in scores]
    result = effort_unaware_metrics(labels, scores)

    assert result.auc == pytest.approx(sklearn_metrics.roc_auc_score(labels, scores), abs=1e-12)
    assert result.f1 == pytest.approx(sklearn_metrics.f1_score(labels, predicted), abs=1e-12)
    assert result.precision == pytest.approx(
        sklearn_metrics.precision_score(labels, predicted), abs=1e-12
    )
    assert result.mcc == pytest.approx(
        sklearn_metrics.matthews_corrcoef(labels, predicted), abs=1e-12
    )
