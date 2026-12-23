"""评估指标的读时重算（C8）：按仓库当前缺陷阈值重算 F1 / Precision / Recall / MCC。

训练阶段只留存测试集打分，不写评估指标，也不写评估时间；模型是否已评估以
``model_run.evaluated_at`` 为准。未评估的模型不返回任何计算指标，避免把训练
阶段的旧存值当成当前结果。

口径见 OpenSpec `model-training`：

- 判定为正类的阈值取仓库 ``defect_threshold``（未配置时用全局默认 0.5）；
  全局模型与数据集模型（``repository_id`` 为空）取所属账号当前阈值；
- AUC 与 effort-aware 指标与阈值无关，沿用评估时落库的值；
- 没有 ``test_scores`` 的历史记录回落存值，并让 ``threshold`` 为 ``None``。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.offline.metrics import effort_unaware_metrics
from app.services.thresholds import current_threshold, threshold_for


def threshold_for_run(session: Session, run: ModelRun) -> float:
    """返回该模型评估时使用的判定阈值。

    仓库模型取仓库阈值；全局模型与数据集模型（``repository_id`` 为空）取所属
    账号当前保存的阈值（未保存时回退全局默认 0.5），与账号级阈值操作一致。
    """
    if run.repository_id is None:
        return current_threshold(session, run.owner_id)
    repository = session.get(Repository, run.repository_id)
    if repository is None:
        # 仓库被删除后模型记录仍在（repository_id 置空），按账号当前阈值展示
        return current_threshold(session, run.owner_id)
    return threshold_for(repository)


def metrics_for_run(session: Session, run: ModelRun) -> dict[str, Any]:
    """按当前阈值重算一组评估指标；尚未评估的模型返回全空指标。

    已评估的模型用留存的测试集打分按当前阈值重算 F1 / Precision / Recall /
    MCC；历史记录没有测试集打分时回落训练/评估存值，``recall`` 与
    ``threshold`` 为 ``None``。
    """
    if run.evaluated_at is None:
        return {
            "f1": None,
            "precision": None,
            "recall": None,
            "mcc": None,
            "threshold": None,
        }

    stored = run.test_scores or {}
    labels = stored.get("labels")
    scores = stored.get("scores")
    if not labels or not scores or len(labels) != len(scores):
        return {
            "f1": run.f1,
            "precision": run.precision,
            "recall": None,
            "mcc": run.mcc,
            "threshold": None,
        }

    threshold = threshold_for_run(session, run)
    computed = effort_unaware_metrics(labels, scores, threshold=threshold)
    return {
        "f1": computed.f1,
        "precision": computed.precision,
        "recall": computed.recall,
        "mcc": computed.mcc,
        "threshold": threshold,
    }


__all__ = ["metrics_for_run", "threshold_for_run"]
