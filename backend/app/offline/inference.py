"""批量推理：对提交的特征向量打分，并把预测结果幂等写入数据库（任务 6.4 / 6.6）。

- **6.6**：推理只依赖已加载的模型产物（见 :mod:`app.offline.artifact`），不重新训练；
- **6.4**：写入以「提交 + 模型」为幂等键，重复推理只更新既有结果，不产生重复行。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.prediction import Prediction, classify_risk
from app.offline.models import DefectModel, Features
from app.repositories import PredictionRepo
from app.services.prediction_retention import prune_for_commits


@dataclass(frozen=True)
class PredictionBatch:
    """一次批量推理的写入统计。"""

    model_run_id: int
    predicted: int
    """本次处理的提交数。"""

    created: int
    """新增的预测行数。"""

    updated: int
    """覆盖既有预测的行数。"""


def predict_probabilities(
    model: DefectModel,
    features: Features,
    *,
    history: Features | None = None,
) -> list[float]:
    """对一批特征向量打分，返回取值于 [0, 1] 的缺陷概率。

    概率越界说明模型实现有问题，直接报错而不是静默截断——截断会让上层误以为
    模型正常，属于不报错的降级。
    """
    probabilities = model.predict_proba(features, history=history)
    for probability in probabilities:
        if not 0.0 <= probability <= 1.0:
            raise ValueError(f"模型 {model.name} 输出越界概率：{probability}")
    return probabilities


def persist_predictions(
    session: Session,
    model_run: ModelRun,
    rows: Sequence[tuple[int, float]],
    *,
    threshold: float | None = None,
) -> PredictionBatch:
    """把 ``(提交 id, 缺陷概率)`` 幂等写入 prediction 表。

    风险等级由 :func:`app.models.prediction.classify_risk` 从概率派生，
    不接受调用方另行传入，避免概率与等级在两处各算各的而漂移。
    """
    repo = PredictionRepo(session)
    commit_ids = [commit_id for commit_id, _ in rows]
    existing = repo.existing_commit_ids(model_run.id, commit_ids)

    for commit_id, probability in rows:
        # 调用方给了仓库级阈值就按它判定，否则沿用全局默认 0.5
        risk = (
            classify_risk(probability, threshold)
            if threshold is not None
            else classify_risk(probability)
        )
        repo.upsert(
            Prediction(
                commit_id=commit_id,
                model_run_id=model_run.id,
                risk_probability=probability,
                risk_level=risk.value,
            )
        )

    # 同一批提交只保留本次模型的结果：风险列表只展示一份，
    # 旧模型留下的预测行不再保留（否则行数会随模型数量线性增长）。
    session.execute(
        delete(Prediction).where(
            Prediction.commit_id.in_(commit_ids),
            Prediction.model_run_id != model_run.id,
        )
    )
    # 同一仓库只保留最近一次预测：历史模型的预测行不再被读取，留着只会线性膨胀
    prune_for_commits(session, list(commit_ids))
    session.commit()
    created = sum(1 for commit_id in commit_ids if commit_id not in existing)
    return PredictionBatch(
        model_run_id=model_run.id,
        predicted=len(rows),
        created=created,
        updated=len(rows) - created,
    )


def predict_and_persist(
    session: Session,
    model: DefectModel,
    model_run: ModelRun,
    features: Features,
    commit_ids: Sequence[int],
    *,
    history: Features | None = None,
    threshold: float | None = None,
) -> PredictionBatch:
    """打分 + 落库的完整入口：模型产物加载后的批量推理（6.6）。"""
    if len(features) != len(commit_ids):
        raise ValueError(f"特征行数（{len(features)}）与提交数（{len(commit_ids)}）不一致")
    probabilities = predict_probabilities(model, features, history=history)
    rows = list(zip(commit_ids, probabilities, strict=True))
    return persist_predictions(session, model_run, rows, threshold=threshold)
