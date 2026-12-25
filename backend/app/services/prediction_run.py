"""A6 跨仓库预测：用某个模型（可以是别的仓库训练的）预测任意仓库的提交。

校验要点：

- 模型产物必须存在，否则请先训练；
- 目标仓库必须有所需特征集的数据，特征集不匹配返回 FEATURE_SET_MISMATCH；
- 语义特征集下跳过缺语义向量的提交，并在响应里报告跳过数量。
"""

from __future__ import annotations

import threading
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.offline.artifact import load_model
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN
from app.offline.inference import persist_predictions
from app.offline.normalization import scale_for_model
from app.offline.pipeline import HISTORY_STEPS, history_windows, input_feature_names
from app.offline.samples import Sample
from app.repositories import FeatureVectorRepo
from app.services.locks import repository_lock
from app.services.model_management import models_dir
from app.services.model_scope import scope_of
from app.services.thresholds import threshold_for

# 同一进程内串行化预测写库：SQLite 下并发 upsert 会撞唯一约束/锁；
# 生产多进程部署时由数据库唯一约束兜底，这里主要保证单进程演示环境稳定。
_PREDICTION_WRITE_LOCK = threading.Lock()


def _sample_for_history(commit, vector) -> Sample | None:
    """构造序列模型历史窗口所需的样本；14 维特征不完整时跳过，避免用零值污染历史。"""
    values: dict[str, float] = {}
    for name, column in FEATURE_TO_COLUMN.items():
        value = getattr(vector, column)
        if value is None:
            return None
        values[name] = float(value)
    return Sample(
        commit_hash=commit.commit_hash,
        committed_at=commit.committed_at,
        features=values,
        label=bool(commit.is_defect_introducing),
    )


def run_prediction(session: Session, *, model_run_id: int, repository_id: int) -> dict:
    """用指定模型预测目标仓库，返回预测摘要与模型来源。"""
    with _PREDICTION_WRITE_LOCK:
        return _run_prediction_locked(
            session, model_run_id=model_run_id, repository_id=repository_id
        )


def _run_prediction_locked(session: Session, *, model_run_id: int, repository_id: int) -> dict:
    model = session.get(ModelRun, model_run_id)
    if model is None:
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)

    repository = session.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")

    artifact = Path(models_dir()) / f"{model.id}.pkl"
    if not artifact.is_file():
        raise ApiError(ErrorCode.PREDICTION_NOT_READY, "模型产物不存在，请重新训练该模型")

    vectors = FeatureVectorRepo(session).list_by_repository(
        repository.id,
        feature_set=model.feature_set,
        include_superset=model.feature_set == FeatureSet.KAMEI14.value,
    )
    if not vectors:
        raise ApiError(
            ErrorCode.FEATURE_SET_MISMATCH,
            f"目标仓库没有特征集 {model.feature_set} 的数据，无法用该模型预测",
        )

    wants_semantic = model.feature_set in {
        FeatureSet.SEMANTIC.value,
        FeatureSet.KAMEI14_SEMANTIC.value,
    }
    semantic_dim = next(
        (len(vector.semantic_vector) for vector, _ in vectors if vector.semantic_vector), None
    )
    if wants_semantic and not semantic_dim:
        raise ApiError(
            ErrorCode.FEATURE_SET_MISMATCH,
            "模型使用语义特征集，但目标仓库没有语义向量",
        )

    names = input_feature_names(model.feature_set, semantic_dim)
    history_samples = [
        sample
        for vector, commit in vectors
        if (sample := _sample_for_history(commit, vector)) is not None
    ]
    windows = history_windows(history_samples)
    pad = [0.0] * (HISTORY_STEPS * len(ALL_FEATURES))

    commit_ids: list[int] = []
    features: list[list[float]] = []
    history: list[list[float]] = []
    for vector, commit in vectors:
        if wants_semantic and not vector.semantic_vector:
            continue
        row: list[float] = []
        missing_feature = False
        for name in names:
            column = FEATURE_TO_COLUMN.get(name)
            if column is not None:
                value = getattr(vector, column)
                # 缺失特征不能当 0 喂模型：跳过该提交，计入 skipped
                if value is None:
                    missing_feature = True
                    break
                row.append(float(value))
            else:
                row.append(float(vector.semantic_vector[int(name[1:])]))
        if missing_feature:
            continue
        commit_ids.append(commit.id)
        features.append(row)
        history.append(windows.get(commit.commit_hash, pad))

    if not commit_ids:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY, "目标仓库没有可预测的提交")

    # 训练时做过 min-max 缩放，推理复用模型自带的区间；旧模型无区间则原样喂入
    features = scale_for_model(names, features, model)

    model_object = load_model(artifact)
    probabilities = model_object.predict_proba(features, history=history)
    threshold = threshold_for(repository)
    with repository_lock(session, repository_id):
        batch = persist_predictions(
            session,
            model,
            list(zip(commit_ids, probabilities, strict=True)),
            threshold=threshold,
        )

    # 仓库内模型按归属区分 repo / cross；repository_id 为空时交给 scope_of，
    # 区分全局兜底模型（global）与公开数据集训练出的模型（dataset）。
    if model.repository_id == repository.id:
        scope = "repo"
    elif model.repository_id is None:
        scope = scope_of(model)
    else:
        scope = "cross"
    return {
        "model_run_id": model.id,
        "model_name": model.name,
        "model_source_repository_id": model.repository_id,
        "model_scope": scope,
        "repository_id": repository.id,
        "feature_set": model.feature_set,
        "predicted": batch.predicted,
        "created": batch.created,
        "updated": batch.updated,
        "skipped": len(vectors) - len(commit_ids),
    }
