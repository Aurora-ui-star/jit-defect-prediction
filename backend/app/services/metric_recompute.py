"""阈值变更后重算 effort-unaware 指标（C8）。

判定阈值决定「哪些提交算有缺陷」，因此 F1 / Precision / Recall / MCC 会随阈值变化；
AUC 只依赖概率排序，不随阈值变化。重算的数据来源有两种：

1. **测试集快照**（优先）：训练时把测试集标签与预测概率写进
   ``model_run.config["evaluation_sample"]``，重算时直接复用，指标与训练当天可复现；
2. **该仓库的既有预测**（回退）：旧模型没有快照，只能用它在本仓库产出的、
   已标注提交的预测近似。样本分布与训练测试集不同，指标只能作为参考，
   因此把 ``config["metrics_source"]`` 标成 ``predictions`` 以便页面区分。
"""

from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.offline.metrics import effort_unaware_metrics

EVALUATION_SAMPLE = "evaluation_sample"
SOURCE_TEST_SPLIT = "test_split"
SOURCE_PREDICTIONS = "predictions"


def _sample_from_config(config: Mapping | None) -> tuple[list[int], list[float]] | None:
    """读取测试集快照；没有或不完整时返回 None。"""
    if not isinstance(config, Mapping):
        return None
    sample = config.get(EVALUATION_SAMPLE)
    if not isinstance(sample, Mapping):
        return None
    labels = sample.get("labels")
    scores = sample.get("scores")
    if not isinstance(labels, list) or not isinstance(scores, list):
        return None
    if not labels or len(labels) != len(scores):
        return None
    return [int(label) for label in labels], [float(score) for score in scores]


def _sample_from_predictions(
    session: Session, model_run_id: int, repository_id: int
) -> tuple[list[int], list[float]] | None:
    """回退口径：用该模型在本仓库已标注提交上的预测拼出样本。"""
    rows = session.execute(
        select(Prediction.risk_probability, Commit.is_defect_introducing)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Prediction.model_run_id == model_run_id)
        .where(Commit.repository_id == repository_id)
        .where(Commit.is_defect_introducing.is_not(None))
    ).all()
    if not rows:
        return None
    return [int(label) for _, label in rows], [float(score) for score, _ in rows]


def _related_models(session: Session, repository: Repository) -> list[ModelRun]:
    """需要重算的模型：本仓库训练的模型，以及在本仓库产出过预测的跨仓库模型。"""
    owned = session.scalars(
        select(ModelRun)
        .where(ModelRun.repository_id == repository.id)
        .where(ModelRun.status == "DONE")
    )
    cross = session.scalars(
        select(ModelRun)
        .join(Prediction, Prediction.model_run_id == ModelRun.id)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository.id)
        .where(ModelRun.repository_id.is_not(None))
        .where(ModelRun.repository_id != repository.id)
        .distinct()
    )
    merged: dict[int, ModelRun] = {model.id: model for model in owned}
    merged.update({model.id: model for model in cross})
    return list(merged.values())


def recompute_threshold_metrics(
    session: Session,
    repository: Repository,
    threshold: float,
) -> int:
    """按新阈值重算相关模型的指标并落库，返回实际重算的模型数。"""
    recomputed = 0
    for model in _related_models(session, repository):
        config = dict(model.config or {})
        sample = _sample_from_config(config)
        source = SOURCE_TEST_SPLIT
        if sample is None:
            sample = _sample_from_predictions(session, model.id, repository.id)
            source = SOURCE_PREDICTIONS
        if sample is None:
            continue

        labels, scores = sample
        metrics = effort_unaware_metrics(labels, scores, threshold=threshold)
        model.auc = metrics.auc
        model.f1 = metrics.f1
        model.precision = metrics.precision
        model.recall = metrics.recall
        model.mcc = metrics.mcc
        model.threshold = threshold
        config["metrics_source"] = source
        model.config = config
        recomputed += 1

    if recomputed:
        session.commit()
    return recomputed
