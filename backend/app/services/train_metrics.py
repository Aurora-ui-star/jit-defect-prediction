"""训练集指标：训练完成后立即在训练集上计算一份自查指标。

指标与评估页口径一致，只是数据源换成训练集；结果存入模型配置的
``train_metrics`` 字段，供训练页展示，不代表测试集效果。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.offline.metrics import effort_unaware_metrics, popt, recall_at_effort


def build_train_metrics(
    labels: Sequence[int],
    scores: Sequence[float],
    effort: Sequence[float],
    threshold: float,
) -> dict[str, Any]:
    """按给定阈值计算训练集指标，并做六位小数舍入。"""
    unaware = effort_unaware_metrics(labels, scores, threshold=threshold)
    return {
        "samples": len(labels),
        "threshold": threshold,
        "auc": round(unaware.auc, 6),
        "f1": round(unaware.f1, 6),
        "precision": round(unaware.precision, 6),
        "recall": round(unaware.recall, 6),
        "mcc": round(unaware.mcc, 6),
        "recall_at_20pct_loc": round(recall_at_effort(labels, scores, effort), 6),
        "popt": round(popt(labels, scores, effort), 6),
    }
