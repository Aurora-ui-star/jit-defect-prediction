"""A2 全局模型：用所有仓库的已标注样本训练一个跨仓库兜底模型。

- `model_run.repository_id = NULL` 表示全局模型；
- 本仓库无法训练 / 没有本仓库模型时，风险列表与离线预测回退到全局模型；
- 训练产出与普通批次共享 `batch_id` / `config` / 逐模型状态字段。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.offline.artifact import save_model
from app.offline.models import ModelRegistry
from app.offline.normalization import bounds_to_config, fit_bounds, scale_rows
from app.offline.pipeline import MIN_TEST_POSITIVES, history_windows
from app.offline.samples import InsufficientSamplesError, split_by_time
from app.offline.training import TrainingData, train_all, training_data_from_samples
from app.repositories import FeatureVectorRepo
from app.services.model_cleanup import prune_models
from app.services.model_management import models_dir
from app.services.model_metrics import threshold_for_run
from app.services.model_runs import register_default_model
from app.services.train_metrics import build_train_metrics
from app.services.training_batches import (
    _feature_names,
    _models_map,
    _sample_from_row,
    validate_config,
)
from app.tenancy import tenancy_enabled

#: 全局模型默认训练全部 8 个算法；样本量大时深度模型较慢，用下面的样本上限兜住
DEFAULT_GLOBAL_MODELS = (
    "logistic",
    "random_forest",
    "xgboost",
    "naive_bayes",
    "dnn",
    "cnn",
    "lstm",
    "transformer",
)

#: 全局训练最多使用的样本数：超限时保留**最新**的样本，丢弃最旧的。
#: 老提交的特征分布与当前代码差异大，丢弃它们对兜底模型更有利，也能保证耗时可控。
GLOBAL_MAX_SAMPLES = 15000
#: 全局训练不给深度模型传超参时使用的小一档默认值（与数据集训练保持一致）
GLOBAL_DEFAULT_EPOCHS = 8
GLOBAL_DEFAULT_LEARNING_RATE = 0.005
GLOBAL_DEFAULT_HIDDEN = 32


def train_global_model(session: Session, payload: dict, *, owner_id: int | None = None) -> dict:
    """用所有仓库样本训练全局模型，返回本次模型结果的 payload。

    训练阶段只留存测试集打分，不计算指标、不按 AUC 切换生效模型；仅在全局
    作用域尚无生效模型时登记一个默认模型，评估完成后由评估动作按 AUC 维护。
    """
    config = validate_config(
        feature_set=payload.get("feature_set", FeatureSet.KAMEI14.value),
        models=payload.get("models") or list(DEFAULT_GLOBAL_MODELS),
        train_ratio=payload.get("train_ratio", 0.8),
        epochs=payload.get("epochs") or GLOBAL_DEFAULT_EPOCHS,
        learning_rate=payload.get("learning_rate") or GLOBAL_DEFAULT_LEARNING_RATE,
        hidden=payload.get("hidden") or GLOBAL_DEFAULT_HIDDEN,
        hyperparams=payload.get("hyperparams"),
    )

    # 传了仓库范围就只取这些仓库的样本；空列表/未传表示全部仓库
    repository_ids = sorted(
        {int(item) for item in (payload.get("repository_ids") or []) if int(item) > 0}
    )
    if repository_ids:
        config["repository_ids"] = repository_ids

    feature_set = config["feature_set"]
    rows = FeatureVectorRepo(session).list_all_labeled(
        feature_set=feature_set,
        include_superset=feature_set == FeatureSet.KAMEI14.value,
    )
    if owner_id is not None and tenancy_enabled():
        # 全局模型只能用发起者自己账号（含历史无主仓库）的样本训练，
        # 否则任一账号都能把别人的仓库数据训进自己的兜底模型。
        owned_repository_ids = set(
            session.scalars(
                select(Repository.id).where(
                    or_(Repository.owner_id == owner_id, Repository.owner_id.is_(None))
                )
            )
        )
        rows = [row for row in rows if row[1].repository_id in owned_repository_ids]
    if repository_ids:
        rows = [row for row in rows if row[1].repository_id in repository_ids]
    with_semantic = feature_set in {
        FeatureSet.SEMANTIC.value,
        FeatureSet.KAMEI14_SEMANTIC.value,
    }
    samples = [
        sample
        for vector, commit in rows
        if (sample := _sample_from_row(vector, commit, with_semantic=with_semantic))
    ]
    if not samples:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            "没有任何仓库有已标注且特征完整的样本，无法训练全局模型",
        )

    # 样本上限：按提交时间排序后保留最新的一批，避免全局训练越跑越慢
    samples.sort(key=lambda sample: sample.committed_at)
    if len(samples) > GLOBAL_MAX_SAMPLES:
        samples = samples[-GLOBAL_MAX_SAMPLES:]

    try:
        train, test = split_by_time(samples, train_ratio=config["train_ratio"])
    except InsufficientSamplesError as exc:
        raise ApiError(ErrorCode.INSUFFICIENT_LABELED_SAMPLES, str(exc)) from exc

    test_positives = sum(1 for sample in test if sample.label)
    if test_positives < MIN_TEST_POSITIVES:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            f"全局测试集正例仅 {test_positives} 个（门槛 {MIN_TEST_POSITIVES}）",
        )

    feature_names = _feature_names(train, config["feature_set"])
    data_train = training_data_from_samples(train, feature_names=feature_names)
    data_test = training_data_from_samples(test, feature_names=feature_names)
    # 与仓库内训练同口径：区间只用训练集拟合，再变换两侧，随模型保存
    bounds = fit_bounds(feature_names, data_train.features)
    data_train = TrainingData(
        features=scale_rows(feature_names, data_train.features, bounds),
        labels=data_train.labels,
        commit_hashes=data_train.commit_hashes,
    )
    data_test = TrainingData(
        features=scale_rows(feature_names, data_test.features, bounds),
        labels=data_test.labels,
        commit_hashes=data_test.commit_hashes,
    )
    normalization = {"method": "min-max", "fit": "train_split", **bounds_to_config(bounds)}
    windows = history_windows(samples)
    history_train = [windows[sample.commit_hash] for sample in train]
    history_test = [windows[sample.commit_hash] for sample in test]
    effort = [
        float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))
        for sample in test
    ]
    effort_train = [
        float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))
        for sample in train
    ]

    batch_id = uuid.uuid4().hex
    config["split"] = {"train_samples": len(train), "test_samples": len(test)}
    config["scope"] = "global"
    models_map = _models_map()
    registry = ModelRegistry()
    for model_type in config["models"]:
        registry.register(model_type, models_map[model_type])

    runs: dict[str, ModelRun] = {}
    for model_type in config["models"]:
        run = ModelRun(
            name=f"global-{model_type}-{batch_id[:6]}",
            model_type=model_type,
            feature_set=config["feature_set"],
            repository_id=None,
            batch_id=batch_id,
            config=config,
            status="PENDING",
        )
        session.add(run)
        run.owner_id = owner_id
        runs[model_type] = run
    session.flush()
    session.commit()

    report = train_all(
        data_train.features,
        data_train.labels,
        registry=registry,
        history=history_train,
        hyperparams=config.get("hyperparams"),
    )

    artifacts_dir = Path(models_dir())
    for model_type, run in runs.items():
        model = report.models.get(model_type)
        if model is None:
            run.status = "FAILED"
            run.error = report.error_of(model_type) or "训练失败"
            continue
        scores = model.predict_proba(data_test.features, history=history_test)
        # 训练阶段只留存测试集打分：指标由用户显式评估后计算并落库
        run.test_scores = {
            "labels": [int(label) for label in data_test.labels],
            "scores": [float(score) for score in scores],
            "effort": [float(value) for value in effort],
        }
        train_scores = model.predict_proba(data_train.features, history=history_train)
        # 每个模型独立 config：同一批 run 共享对象，归一化区间按模型各存一份
        run.config = {
            **config,
            "normalization": normalization,
            "train_metrics": build_train_metrics(
                data_train.labels,
                train_scores,
                effort_train,
                threshold_for_run(session, run),
            ),
        }
        run.trained_at = datetime.now(UTC).replace(tzinfo=None)
        run.status = "DONE"
        session.flush()
        save_model(model, artifacts_dir / f"{run.id}.pkl")

    # 训练不比较 AUC、不切换已有生效模型，也不动仓库/数据集作用域的生效标记；
    # 仅在全局作用域尚无生效模型时登记默认模型（数据集模型不参与全局登记）。
    done = [run for run in runs.values() if run.status == "DONE"]
    register_default_model(session, done)
    session.commit()
    prune_models(session)

    result = done[0] if done else next(iter(runs.values()))
    return {
        "id": result.id,
        "name": result.name,
        "model_type": result.model_type,
        "feature_set": result.feature_set,
        "trained_at": result.trained_at.isoformat() if result.trained_at else None,
        "evaluated_at": result.evaluated_at.isoformat() if result.evaluated_at else None,
        "auc": result.auc,
        "f1": result.f1,
        "precision": result.precision,
        "mcc": result.mcc,
        "recall_at_20pct_loc": result.recall_at_20pct_loc,
        "popt": result.popt,
        "is_active": result.is_active,
        "batch_id": result.batch_id,
        "repository_id": None,
    }


def global_model(session: Session, *, owner_id: int | None = None) -> ModelRun | None:
    """返回当前生效的全局模型；没有生效全局模型时返回 None。

    只认 `is_active`：仓库里可能残留历史全局模型（未生效），它们不应被兜底使用；
    已删除的模型与数据集模型（同为 repository_id 为空）也不能作为全局兜底。
    启用租户隔离时只使用 `owner_id` 自己账号（或无主的遗留模型）训练的全局模型。
    """
    from app.services.model_scope import SCOPE_GLOBAL, scope_of

    rows = session.scalars(
        select(ModelRun)
        .where(ModelRun.is_active.is_(True))
        .where(ModelRun.repository_id.is_(None))
        .where(ModelRun.deleted_at.is_(None))
        .order_by(ModelRun.id.asc())
    )
    by_owner = None
    legacy = None
    for model in rows:
        if scope_of(model) != SCOPE_GLOBAL:
            continue
        if tenancy_enabled() and model.owner_id not in (None, owner_id):
            continue
        if model.owner_id == owner_id:
            by_owner = model
            break
        if model.owner_id is None:
            legacy = model
    return by_owner or legacy
