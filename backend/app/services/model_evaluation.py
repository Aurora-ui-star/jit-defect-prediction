"""模型评估：把训练时留存的测试集打分算成指标并落库。

为什么单独一步而不是训练时顺手算掉：
训练完自动算出一堆 AUC / F1 / Popt，用户既不知道这些数按什么阈值算，
也看不出它们会不会影响已有结论。评估是一次显式动作，谁按了什么口径评的
一目了然；也让「训练」与「评价训练结果」两件事分开——后者本来就需要人看。

评估的输入只有一个：训练时留存的 `test_scores`（标签 + 分数 + 改动行数）。
所以它不需要重新加载模型，也不需要重跑训练；同一份打分反复评估结果一致。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.model_run import ModelRun
from app.offline.metrics import effort_unaware_metrics, popt, recall_at_effort
from app.services.model_metrics import threshold_for_run
from app.services.model_runs import register_best_model

#: 训练时落指标用的固定阈值。评估时 F1/Precision/Recall 改按仓库当前阈值重算，
#: 但 MCC 与 AUC 与阈值无关 —— MCC 按 0.5 存是为了与历史记录口径一致。
DEFAULT_THRESHOLD = 0.5


def _extract_scores(run: ModelRun) -> tuple[list[int], list[float], list[float]]:
    """取出训练时留存的测试集打分；缺失或不一致时给出可读的失败原因。"""
    stored: dict[str, Any] = run.test_scores or {}
    labels = stored.get("labels") or []
    scores = stored.get("scores") or []
    if not labels or not scores or len(labels) != len(scores):
        raise ApiError(
            ErrorCode.PREDICTION_NOT_READY,
            "这个模型没有留存测试集打分，无法评估。"
            "常见原因是它由更早的版本训练，请重新训练一次再评估。",
        )
    # 老数据没有 effort：effort-aware 指标只能算成 null，其余指标照常
    effort = stored.get("effort") or []
    if len(effort) != len(labels):
        effort = []
    return (
        [int(label) for label in labels],
        [float(score) for score in scores],
        [float(value) for value in effort],
    )


def evaluate_model(session: Session, run: ModelRun) -> dict[str, Any]:
    """按当前仓库阈值评估一个模型，把指标写回记录并打上评估时间。"""
    if run.status != "DONE":
        raise ApiError(
            ErrorCode.PREDICTION_NOT_READY,
            f"模型尚未训练完成（当前状态 {run.status}），无法评估",
        )

    labels, scores, effort = _extract_scores(run)
    threshold = threshold_for_run(session, run)

    # F1 / Precision / Recall 用仓库当前阈值：用户调过阈值后重新评估，
    # 得到的就是「按我现在这条判定线，这个模型表现如何」
    unaware = effort_unaware_metrics(labels, scores, threshold=threshold)
    run.auc = unaware.auc
    run.f1 = unaware.f1
    run.precision = unaware.precision
    # MCC 与阈值有关，但历史列一直按 0.5 存；这里保持同一口径，
    # 否则新旧模型之间 MCC 不可比
    run.mcc = effort_unaware_metrics(labels, scores, threshold=DEFAULT_THRESHOLD).mcc

    if effort:
        run.recall_at_20pct_loc = recall_at_effort(labels, scores, effort)
        run.popt = popt(labels, scores, effort)
    else:
        # 没有 effort 就没法算 effort-aware 指标，置空比编一个数诚实
        run.recall_at_20pct_loc = None
        run.popt = None

    run.evaluated_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()

    # 评估完才有 AUC，此时才谈得上「谁最优」。
    # 训练阶段不再登记生效模型（那时没有指标可比），登记挪到这里：
    # 一个仓库第一次训练并评估后，才有生效模型可用。
    # 选优口径取自训练配置（默认 AUC），Popt 缺失时由 register_best_model 回落。
    metric = (run.config or {}).get("selection_metric", "auc")
    register_best_model(session, [run], metric=metric)

    return {
        "model_run_id": run.id,
        "name": run.name,
        "model_type": run.model_type,
        "feature_set": run.feature_set,
        "evaluated_at": run.evaluated_at.isoformat() if run.evaluated_at else None,
        "threshold": threshold,
        "samples": len(labels),
        "metrics": {
            "auc": run.auc,
            "f1": run.f1,
            "precision": run.precision,
            "recall": unaware.recall,
            "mcc": run.mcc,
            "recall_at_20pct_loc": run.recall_at_20pct_loc,
            "popt": run.popt,
        },
    }


__all__ = ["evaluate_model", "DEFAULT_THRESHOLD"]
