"""评估指标的读时重算（C8）：按仓库当前风险阈值重算 F1 / Precision / Recall。

训练时用默认 0.5 阈值算好的指标写进 ``model_run``，审计口径保留不变；评估页需要的是
「按用户设置的风险阈值，这个模型现在表现如何」，因此在查询时用留存的测试集打分重算。

口径见 OpenSpec `model-training`「评估指标随风险阈值重算」：

- 判定为正类的阈值取仓库 ``threshold_high``（高风险下界），全局模型取全局默认值；
- AUC 与 effort-aware 指标与阈值无关，沿用训练时的值；
- 没有 ``test_scores`` 的历史记录回落存值，并让 ``threshold`` 为 ``None``，
  避免把 0.5 口径的值伪装成按当前阈值算出的结果。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.offline.metrics import effort_unaware_metrics
from app.services.thresholds import thresholds_for


def threshold_for_run(session: Session, run: ModelRun) -> float:
    """返回该模型评估时使用的判定阈值：仓库模型取仓库阈值，全局模型取默认值。"""
    if run.repository_id is None:
        return float(get_settings().risk_threshold_high)
    repository = session.get(Repository, run.repository_id)
    if repository is None:
        # 仓库被删除后模型记录仍在（repository_id 置空），按全局默认口径展示
        return float(get_settings().risk_threshold_high)
    high, _medium = thresholds_for(repository)
    return high


def metrics_for_run(session: Session, run: ModelRun) -> dict[str, Any]:
    """按当前阈值重算一组评估指标；无测试集打分时回落训练时存值。

    ``recall`` 与 ``threshold`` 在历史记录上为 ``None``：历史列里没有存 recall，
    也不存在「这次是按哪个阈值算的」这一事实。
    """
    stored = run.test_scores or {}
    labels = stored.get("labels")
    scores = stored.get("scores")
    if not labels or not scores or len(labels) != len(scores):
        return {
            "f1": run.f1,
            "precision": run.precision,
            "recall": None,
            "threshold": None,
        }

    threshold = threshold_for_run(session, run)
    computed = effort_unaware_metrics(labels, scores, threshold=threshold)
    return {
        "f1": computed.f1,
        "precision": computed.precision,
        "recall": computed.recall,
        "threshold": threshold,
    }


__all__ = ["metrics_for_run", "threshold_for_run"]
