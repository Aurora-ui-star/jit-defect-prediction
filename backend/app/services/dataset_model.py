"""公开数据集独立训练：用数据集自带的特征与标签训练跨仓库模型。

与仓库训练的区别只在输入：样本来自数据集（`CsvLayout.feature_columns` 解析），
不依赖任何仓库的提交或特征。训练完成后模型登记为跨仓库模型（`repository_id` 为空），
可直接用于任意仓库的预测与解释。

设计见 `openspec/changes/add-dataset-model-training/design.md`。
"""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.db.session import SessionLocal
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.offline.artifact import save_model
from app.offline.datasets import get_loader
from app.offline.features import ALL_FEATURES
from app.offline.models import ModelRegistry
from app.offline.normalization import bounds_to_config, fit_bounds, scale_rows
from app.offline.pipeline import MIN_TEST_POSITIVES
from app.offline.samples import InsufficientSamplesError, Sample, split_by_time
from app.offline.training import TrainingData, train_all, training_data_from_samples
from app.services.model_cleanup import prune_models
from app.services.model_management import models_dir
from app.services.model_metrics import threshold_for_run
from app.services.train_metrics import build_train_metrics
from app.services.training_batches import _models_map, validate_config

#: 公开数据集支持全部已注册模型：深度模型在不传历史窗口时退化为普通前馈网络
#: （`deep_models.py` 的 `_history_dim = len(history[0]) if history else 0`），
#: 因此不需要像仓库训练那样构造「前 K 条提交」的序列输入。
SUPPORTED_MODELS: tuple[str, ...] = (
    "logistic",
    "random_forest",
    "xgboost",
    "naive_bayes",
    "dnn",
    "cnn",
    "lstm",
    "transformer",
)

#: 默认超参：数据集动辄几十万行，先按「跑得动」的小一档取值。
DEFAULT_EPOCHS = 10
DEFAULT_LEARNING_RATE = 0.005
DEFAULT_HIDDEN = 32

#: 训练来源标记，写入 `model_run.config["scope"]`。
SCOPE = "dataset"


def _dataset_samples(session: Session, dataset: Dataset) -> list[Sample]:
    """读取带特征与提交时间的样本。

    上传的数据集（用户拖入项目 CSV）样本连同特征一起落在 `dataset_sample` 表；
    内置公开数据集只登记元数据，重新调用加载器解析文件，避免把二十多万行写进数据库。
    """
    uploaded = session.scalars(
        select(DatasetSample).where(DatasetSample.dataset_id == dataset.id)
    ).all()
    from_upload = [
        Sample(
            commit_hash=item.commit_hash,
            committed_at=item.committed_at,
            features=item.features or {},
            label=bool(item.is_defect_introducing),
        )
        for item in uploaded
        if item.committed_at is not None
        and item.features
        and item.is_defect_introducing is not None
    ]
    if from_upload:
        return from_upload

    try:
        loader = get_loader(dataset.dataset_key)
    except ApiError as exc:
        raise ApiError(
            ErrorCode.DATASET_FEATURES_MISSING,
            "该数据集没有自带特征，无法独立训练；请使用带 14 维特征列的公开数据集",
        ) from exc

    result = loader.load()
    samples = [
        Sample(
            commit_hash=item.commit_hash,
            committed_at=item.committed_at,
            features=item.features,
            label=bool(item.is_defect_introducing),
        )
        for item in result.samples
        if item.committed_at is not None and item.features
    ]
    if not samples:
        raise ApiError(
            ErrorCode.DATASET_FEATURES_MISSING,
            "数据集缺少特征列或提交时间列，无法按时间切分训练",
        )
    return samples


def start_dataset_training(session: Session, payload: dict, *, owner_id: int | None = None) -> dict:
    """校验请求并启动后台训练，返回批次标识。"""
    dataset_id = payload.get("dataset_id")
    if dataset_id is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND, "请选择一个数据集")
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND, f"数据集 {dataset_id} 不存在")

    if payload.get("feature_set") not in (None, FeatureSet.KAMEI14.value):
        raise ApiError(
            ErrorCode.TRAIN_CONFIG_INVALID,
            f"公开数据集只有 Kamei 14 维专家特征，不支持特征集 {payload.get('feature_set')}",
        )
    config = validate_config(
        feature_set=FeatureSet.KAMEI14.value,
        models=payload.get("models") or list(SUPPORTED_MODELS),
        train_ratio=payload.get("train_ratio", 0.8),
        epochs=payload.get("epochs") or DEFAULT_EPOCHS,
        learning_rate=payload.get("learning_rate") or DEFAULT_LEARNING_RATE,
        hidden=payload.get("hidden") or DEFAULT_HIDDEN,
    )
    unsupported = [item for item in config["models"] if item not in SUPPORTED_MODELS]
    if unsupported:
        raise ApiError(
            ErrorCode.TRAIN_CONFIG_INVALID,
            f"公开数据集训练只支持 {', '.join(SUPPORTED_MODELS)}；不支持：{', '.join(unsupported)}",
        )

    samples = _dataset_samples(session, dataset)
    try:
        train, test = split_by_time(samples, train_ratio=config["train_ratio"])
    except InsufficientSamplesError as exc:
        raise ApiError(ErrorCode.INSUFFICIENT_LABELED_SAMPLES, str(exc)) from exc

    positives = sum(1 for sample in test if sample.label)
    if positives < MIN_TEST_POSITIVES:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            f"数据集测试集正例仅 {positives} 个（门槛 {MIN_TEST_POSITIVES}）",
        )

    batch_id = uuid.uuid4().hex
    config["split"] = {"train_samples": len(train), "test_samples": len(test)}
    config["scope"] = SCOPE
    config["dataset_id"] = dataset.id
    config["dataset_key"] = dataset.dataset_key

    runs: dict[str, ModelRun] = {}
    for model_type in config["models"]:
        run = ModelRun(
            name=f"dataset-{dataset.dataset_key}-{model_type}-{batch_id[:6]}",
            model_type=model_type,
            feature_set=config["feature_set"],
            repository_id=None,
            batch_id=batch_id,
            config=config,
            status="PENDING",
        )
        session.add(run)
        # 数据集模型归属发起训练的账号：内置/公开数据集本身没有 owner，
        # 沿用 dataset.owner_id 会让模型对所有账号可见，还会让阈值按全局口径取值。
        run.owner_id = owner_id if owner_id is not None else dataset.owner_id
        runs[model_type] = run
    session.flush()
    session.commit()

    threading.Thread(
        target=_run_dataset_batch,
        args=(batch_id, dict(config), train, test),
        daemon=True,
    ).start()
    return {
        "batch_id": batch_id,
        "dataset_id": dataset.id,
        "dataset_name": dataset.name,
        "status": "RUNNING",
        "models": list(config["models"]),
        "split": config["split"],
    }


def _run_dataset_batch(
    batch_id: str,
    config: dict,
    train: list[Sample],
    test: list[Sample],
) -> None:
    """后台线程入口：独立 session，避免跨线程复用连接。"""
    with SessionLocal() as session:
        runs = {
            run.model_type: run
            for run in session.scalars(select(ModelRun).where(ModelRun.batch_id == batch_id))
        }
        if not runs:
            return
        try:
            _execute(session, runs, config, train, test)
        except Exception as exc:  # noqa: BLE001 - 失败要落状态，不能让线程静默退出
            session.rollback()
            for run in runs.values():
                if run.status in {"PENDING", "RUNNING"}:
                    run.status = "FAILED"
                    run.error = str(exc)
            session.commit()


def _execute(
    session: Session,
    runs: dict[str, ModelRun],
    config: dict,
    train: list[Sample],
    test: list[Sample],
) -> None:
    """训练、留存测试集打分并保存模型产物（不计算评估指标）。"""
    feature_names = list(ALL_FEATURES)
    data_train = training_data_from_samples(train, feature_names=feature_names)
    data_test = training_data_from_samples(test, feature_names=feature_names)
    # 与仓库训练同口径：区间只用训练集拟合，再变换两侧，随模型保存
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
    effort = [
        float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))
        for sample in test
    ]
    effort_train = [
        float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))
        for sample in train
    ]

    models_map = _models_map()
    registry = ModelRegistry()
    for model_type in config["models"]:
        registry.register(model_type, models_map[model_type])

    report = train_all(
        data_train.features,
        data_train.labels,
        registry=registry,
        # 数据集没有「前 K 条提交」的真实序列，传 None 让深度模型退化为单行前馈网络
        history=None,
        hyperparams=config.get("hyperparams"),
    )

    artifacts_dir = Path(models_dir())
    for model_type, run in runs.items():
        model = report.models.get(model_type)
        if model is None:
            run.status = "FAILED"
            run.error = report.error_of(model_type) or "训练失败"
            continue
        scores = model.predict_proba(data_test.features)
        # 训练阶段只留存测试集打分：指标由用户显式评估后计算并落库
        run.test_scores = {
            "labels": [int(label) for label in data_test.labels],
            "scores": [float(score) for score in scores],
            "effort": [float(value) for value in effort],
        }
        train_scores = model.predict_proba(data_train.features)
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
    session.commit()
    # 只保留每组三份模型，避免数据集模型随训练次数无限增长
    prune_models(session)


__all__ = [
    "DEFAULT_EPOCHS",
    "DEFAULT_HIDDEN",
    "DEFAULT_LEARNING_RATE",
    "SCOPE",
    "SUPPORTED_MODELS",
    "start_dataset_training",
]
