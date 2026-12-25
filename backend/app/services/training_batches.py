"""A1 训练批次服务：只读已算好的特征，按配置训练所选模型。

与离线管线的区别：

- 不克隆、不解析、不重算特征，只读 `feature_vector`；
- 训练集比例、模型列表、超参由请求决定；
- 一次训练写一个 `batch_id`，逐模型状态汇总成批次状态，供训练页轮询。

逐轮指标（`training_epoch`）依赖 C1 给模型 fit 增加 epoch 回调；C1 合并前
深度模型只写最终指标，`history` 返回空数组。
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.core.feature_sets import KAMEI14, feature_set_allows
from app.db.session import SessionLocal
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.models.training_epoch import TrainingEpoch
from app.offline.artifact import save_model
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN
from app.offline.hyperparams import InvalidHyperparameterError, resolve
from app.offline.models import ModelRegistry
from app.offline.normalization import bounds_to_config, fit_bounds, scale_rows
from app.offline.pipeline import MIN_TEST_POSITIVES, history_windows
from app.offline.samples import (
    InsufficientSamplesError,
    Sample,
    split_by_time,
)
from app.offline.training import TrainingData, train_all, training_data_from_samples
from app.repositories import FeatureVectorRepo
from app.services.model_cleanup import prune_models
from app.services.model_management import models_dir
from app.services.model_metrics import metrics_for_run, threshold_for_run
from app.services.model_runs import register_default_model
from app.services.train_metrics import build_train_metrics

VALID_FEATURE_SETS = {item.value for item in FeatureSet}

#: 训练批次创建锁：避免并发请求同时通过「已有运行批次」检查
_START_LOCK = threading.Lock()
DEFAULT_TRAIN_RATIO = 0.8
DEFAULT_EPOCHS = 30
DEFAULT_LEARNING_RATE = 0.01
DEFAULT_HIDDEN = 64
VALID_STATUSES = {"PENDING", "RUNNING", "DONE", "FAILED"}


def _models_map() -> dict[str, type]:
    from app.offline import classic_models, deep_models

    return {**classic_models.MODELS, **deep_models.MODELS}


def validate_config(
    *,
    feature_set: str,
    models: list[str] | None,
    train_ratio: float,
    epochs: int | None = None,
    learning_rate: float | None = None,
    hidden: int | None = None,
    hyperparams: dict[str, dict] | None = None,
) -> dict:
    """校验训练配置，非法时抛 TRAIN_CONFIG_INVALID；返回归一化配置。"""
    if feature_set not in VALID_FEATURE_SETS:
        raise ApiError(ErrorCode.TRAIN_CONFIG_INVALID, f"未知特征集：{feature_set}")

    available = _models_map()
    selected = list(dict.fromkeys(models or sorted(available)))
    unknown = [item for item in selected if item not in available]
    if not selected or unknown:
        raise ApiError(
            ErrorCode.TRAIN_CONFIG_INVALID,
            f"模型取值非法：{unknown or '空列表'}",
        )

    if not 0.5 <= train_ratio <= 0.9:
        raise ApiError(ErrorCode.TRAIN_CONFIG_INVALID, "train_ratio 需在 0.5~0.9 之间")
    if epochs is not None and not 1 <= epochs <= 200:
        raise ApiError(ErrorCode.TRAIN_CONFIG_INVALID, "epochs 需在 1~200 之间")
    if learning_rate is not None and not 0 < learning_rate <= 1:
        raise ApiError(ErrorCode.TRAIN_CONFIG_INVALID, "learning_rate 需在 (0, 1] 之间")
    if hidden is not None and hidden < 1:
        raise ApiError(ErrorCode.TRAIN_CONFIG_INVALID, "hidden 必须为正整数")

    provided = {
        key: dict(values) for key, values in (hyperparams or {}).items() if isinstance(values, dict)
    }
    unselected = [key for key in provided if key not in selected]
    if unselected:
        raise ApiError(
            ErrorCode.TRAIN_CONFIG_INVALID,
            f"超参里出现未选择的模型：{'、'.join(unselected)}",
        )

    # 兼容旧的顶层参数：只作用于深度模型，且不覆盖显式传入的逐模型参数
    deep_keys = {"dnn", "lstm", "cnn", "transformer"}
    for key in selected:
        if key not in deep_keys:
            continue
        target = provided.setdefault(key, {})
        if epochs is not None:
            target.setdefault("epochs", epochs)
        if learning_rate is not None:
            target.setdefault("learning_rate", learning_rate)
        if hidden is not None:
            target.setdefault("hidden", hidden)

    resolved: dict[str, dict] = {}
    for key in selected:
        try:
            resolved[key] = resolve(key, provided.get(key))
        except (InvalidHyperparameterError, TypeError) as exc:
            raise ApiError(ErrorCode.TRAIN_CONFIG_INVALID, str(exc)) from exc

    return {
        "feature_set": feature_set,
        "models": selected,
        "train_ratio": train_ratio,
        "epochs": epochs if epochs is not None else DEFAULT_EPOCHS,
        "learning_rate": learning_rate if learning_rate is not None else DEFAULT_LEARNING_RATE,
        "hidden": hidden if hidden is not None else DEFAULT_HIDDEN,
        "hyperparams": resolved,
    }


def _sample_from_row(
    vector: FeatureVector,
    commit,
    *,
    with_semantic: bool = True,
    with_expert: bool = True,
) -> Sample | None:
    """把一条特征向量转成训练样本；标签缺失或所需特征缺失时返回 None。

    仅语义特征集不要求 14 维专家特征存在（它们可以是 NULL）。
    """
    label_value = commit.is_defect_introducing
    if label_value is None:
        return None
    # 语义特征集训练要求样本真带语义向量，否则列会对不齐
    if with_semantic and not vector.semantic_vector:
        return None

    features: dict[str, float] = {}
    if with_expert:
        for name, column in FEATURE_TO_COLUMN.items():
            feature_value = getattr(vector, column)
            if feature_value is None:
                return None
            features[name] = float(feature_value)

    if with_semantic and vector.semantic_vector:
        for index, semantic_value in enumerate(vector.semantic_vector):
            features[f"s{index}"] = float(semantic_value)

    return Sample(
        commit_hash=commit.commit_hash,
        committed_at=commit.committed_at,
        features=features,
        label=bool(label_value),
    )


def _samples_for_feature_set(
    session: Session, repository: Repository, feature_set: str
) -> list[Sample]:
    """读取某特征集下所有已标注且特征完整的样本。"""
    rows = FeatureVectorRepo(session).list_by_repository(
        repository.id,
        feature_set=feature_set,
        include_superset=feature_set == FeatureSet.KAMEI14.value,
    )
    with_semantic = feature_set in {
        FeatureSet.SEMANTIC.value,
        FeatureSet.KAMEI14_SEMANTIC.value,
    }
    with_expert = feature_set != FeatureSet.SEMANTIC.value
    return [
        sample
        for vector, commit in rows
        if (
            sample := _sample_from_row(
                vector, commit, with_semantic=with_semantic, with_expert=with_expert
            )
        )
    ]


def _feature_names(samples: list[Sample], feature_set: str) -> list[str]:
    """按特征集决定模型输入列序：「仅语义」不喂 14 维专家特征。"""
    semantic = sorted(
        (key for key in samples[0].features if key.startswith("s")),
        key=lambda key: int(key[1:]),
    )
    if feature_set == FeatureSet.SEMANTIC.value:
        return semantic
    return [*ALL_FEATURES, *semantic]


def public_config(config: dict | None) -> dict:
    """批次详情用的配置副本。

    训练配置在准备阶段会被就地补上 ``split``、``normalization``
    等派生字段；接口返回浅拷贝，避免调用方后续修改污染批次记录里的 JSON。
    """
    if not config:
        return {}
    result = dict(config)
    result.pop("train_metrics", None)
    return result


def _batch_payload(session: Session, runs: list[ModelRun]) -> dict:
    config = public_config(runs[0].config) if runs else {}
    statuses = [run.status for run in runs]
    if "FAILED" in statuses:
        status = "FAILED"
    elif any(item in {"PENDING", "RUNNING"} for item in statuses):
        status = "RUNNING"
    else:
        status = "DONE"

    models = []
    for run in runs:
        history = [
            {"epoch": epoch.epoch, "loss": epoch.loss, "val_auc": epoch.val_auc}
            for epoch in sorted(run.epochs, key=lambda item: item.epoch)
        ]
        # 未评估的模型没有指标可给：训练只产出模型，指标要等用户在评估页确认。
        # 这里不再回落任何存值——把 null 原样传出去，前端显示「未评估」，
        # 比显示一串不知道哪来的数字诚实。
        evaluated = run.evaluated_at is not None
        recomputed = metrics_for_run(session, run) if evaluated else None
        models.append(
            {
                "model_run_id": run.id,
                "key": run.model_type,
                "name": run.name,
                "status": run.status,
                "error": run.error,
                "evaluated": evaluated,
                "evaluated_at": run.evaluated_at.isoformat() if run.evaluated_at else None,
                "metrics": (
                    {
                        "auc": run.auc,
                        "f1": recomputed["f1"] if recomputed else None,
                        "precision": recomputed["precision"] if recomputed else None,
                        "recall": recomputed["recall"] if recomputed else None,
                        "mcc": recomputed["mcc"] if recomputed else None,
                        "recall_at_20pct_loc": run.recall_at_20pct_loc,
                        "popt": run.popt,
                        "threshold": recomputed["threshold"] if recomputed else None,
                    }
                    if evaluated
                    else None
                ),
                "history": history,
                "train_metrics": (run.config or {}).get("train_metrics"),
                "is_active": run.is_active,
            }
        )

    return {
        "batch_id": runs[0].batch_id if runs else None,
        "repository_id": runs[0].repository_id if runs else None,
        "owner_id": runs[0].owner_id if runs else None,
        "status": status,
        "message": next((run.error for run in runs if run.error), None),
        "config": config,
        "split": config.get("split"),
        "models": models,
    }


@dataclass(frozen=True)
class _TrainingPrep:
    """一次训练所需的纯数据（可安全传给后台线程）。"""

    config: dict
    feature_names: list[str]
    data_train: TrainingData
    data_test: TrainingData
    history_train: list[list[float]]
    history_test: list[list[float]]
    effort_train: list[float]
    effort: list[float]


def _prepare(
    session: Session,
    repository: Repository,
    config: dict,
    *,
    split_commits: tuple[list[str], list[str]] | None = None,
) -> _TrainingPrep:
    """读取已入库特征、组装样本并按时间切分；不训练。"""
    rows = FeatureVectorRepo(session).list_by_repository(
        repository.id,
        feature_set=config["feature_set"],
        include_superset=config["feature_set"] == FeatureSet.KAMEI14.value,
    )
    with_semantic = config["feature_set"] in {
        FeatureSet.SEMANTIC.value,
        FeatureSet.KAMEI14_SEMANTIC.value,
    }
    with_expert = config["feature_set"] != FeatureSet.SEMANTIC.value

    samples = [
        sample
        for vector, commit in rows
        if (
            sample := _sample_from_row(
                vector, commit, with_semantic=with_semantic, with_expert=with_expert
            )
        )
    ]

    if not samples:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            "该仓库还没有已标注且特征完整的数据，无法训练",
        )

    if split_commits is None:
        try:
            train, test = split_by_time(samples, train_ratio=config["train_ratio"])
        except InsufficientSamplesError as exc:
            raise ApiError(ErrorCode.INSUFFICIENT_LABELED_SAMPLES, str(exc)) from exc
    else:
        train_hashes, test_hashes = split_commits
        by_hash = {sample.commit_hash: sample for sample in samples}
        missing = [
            commit_hash
            for commit_hash in (*train_hashes, *test_hashes)
            if commit_hash not in by_hash
        ]
        if missing:
            raise ApiError(
                ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
                f"特征集 {config['feature_set']} 缺少 {len(missing)} 条对比样本",
            )
        train = [by_hash[commit_hash] for commit_hash in train_hashes]
        test = [by_hash[commit_hash] for commit_hash in test_hashes]

    test_positives = sum(1 for sample in test if sample.label)
    if test_positives < MIN_TEST_POSITIVES:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            f"测试集正例只有 {test_positives} 个（门槛 {MIN_TEST_POSITIVES}），请扩大仓库范围",
        )

    feature_names = _feature_names(train, config["feature_set"])
    windows = history_windows(samples)
    config["split"] = {"train_samples": len(train), "test_samples": len(test)}

    data_train = training_data_from_samples(train, feature_names=feature_names)
    data_test = training_data_from_samples(test, feature_names=feature_names)

    # 归一化区间只用训练集拟合，再变换训练集与测试集：用全量样本拟合会让测试集的
    # min/max 提前泄漏进训练过程，指标会偏乐观。区间随模型保存，推理阶段复用。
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
    config["normalization"] = {
        "method": "min-max",
        "fit": "train_split",
        **bounds_to_config(bounds),
    }

    return _TrainingPrep(
        config=config,
        feature_names=feature_names,
        data_train=data_train,
        data_test=data_test,
        history_train=[windows[sample.commit_hash] for sample in train],
        history_test=[windows[sample.commit_hash] for sample in test],
        effort_train=[
            float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))
            for sample in train
        ],
        effort=[
            float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))
            for sample in test
        ],
    )


def _build_registry(config: dict) -> ModelRegistry:
    models_map = _models_map()
    registry = ModelRegistry()
    for model_type in config["models"]:
        registry.register(model_type, models_map[model_type])
    return registry


def _execute(
    session: Session,
    runs: dict[str, ModelRun],
    config: dict,
    prep: _TrainingPrep,
) -> None:
    """训练、评估、落逐轮指标、保存产物并登记生效模型。"""
    collected: dict[str, list[tuple[int, float | None, float | None]]] = {}

    def on_epoch(model_type: str, epoch: int, loss: float | None, auc: float | None) -> None:
        collected.setdefault(model_type, []).append((epoch, loss, auc))

    report = train_all(
        prep.data_train.features,
        prep.data_train.labels,
        registry=_build_registry(config),
        history=prep.history_train,
        hyperparams=config.get("hyperparams"),
        on_epoch=on_epoch,
    )

    try:
        artifacts_dir = Path(models_dir())
        for model_type in config["models"]:
            run = runs[model_type]
            model = report.models.get(model_type)
            if model is None:
                run.status = "FAILED"
                run.error = report.error_of(model_type) or "训练失败"
                continue

            scores = model.predict_proba(prep.data_test.features, history=prep.history_test)
            # 训练只负责产出模型，不算指标：
            # 指标是一次显式的「评估」动作，由评估页点「开始评估」触发
            # （POST /models/{id}/evaluate）。这样训练页上的数字全部是用户
            # 主动确认过的，不存在「一堆不知道哪来的数」。
            #
            # 但测试集打分必须现在留存：模型已经训好，测试集的标签与分数是评估的
            # 唯一输入，过后再想算就得重跑训练。留存不等于评估——
            # `evaluated_at` 为空，指标列也是空的。
            run.test_scores = {
                "labels": [int(label) for label in prep.data_test.labels],
                "scores": [float(score) for score in scores],
                # effort 也要留：effort-aware 指标（Recall@20%LOC / Popt）依赖它，
                # 而它由测试集里每个提交的改动行数算出，评估时无法从别处恢复
                "effort": [int(value) for value in prep.effort],
            }
            train_scores = model.predict_proba(prep.data_train.features, history=prep.history_train)
            run.config = {
                **(run.config or {}),
                "train_metrics": build_train_metrics(
                    prep.data_train.labels,
                    train_scores,
                    prep.effort_train,
                    threshold_for_run(session, run),
                ),
            }
            run.trained_at = datetime.now(UTC).replace(tzinfo=None)
            run.status = "DONE"
            run.error = None
            # 未评估：让评估页知道该模型还等着用户确认
            run.evaluated_at = None
            session.flush()
            for epoch, loss, auc in collected.get(model_type, []):
                session.add(
                    TrainingEpoch(
                        model_run_id=run.id,
                        epoch=epoch,
                        loss=loss,
                        val_auc=auc,
                    )
                )
            save_model(model, artifacts_dir / f"{run.id}.pkl")

        session.commit()
        # 训练完指定一个**默认**模型，让模型训完就能直接用（预测页会默认选中它）。
        # 注意这不同于「最优」：此时还没有指标，比不出高下；而且只在当前作用域
        # 没有生效模型时才登记，不覆盖用户已在用的那个。
        # 真正的「最优」由评估后调用 register_best_model 按 AUC 选出并替换。
        register_default_model(session, [run for run in runs.values() if run.status == "DONE"])
        # 每组只保留三份模型（默认 + 本批最优 + 历史最优），其余连产物清理
        prune_models(session)
    except Exception as exc:  # noqa: BLE001 - 训练失败要落状态而不是只打日志
        session.rollback()
        for run in runs.values():
            if run.status != "DONE":
                run.status = "FAILED"
                run.error = f"{type(exc).__name__}: {exc}"
        session.commit()
        raise


def _run_batch(batch_id: str, prep: _TrainingPrep, config: dict) -> None:
    """后台线程入口：独立 session，避免跨线程复用连接。"""
    with SessionLocal() as session:
        runs = {
            run.model_type: run
            for run in session.scalars(select(ModelRun).where(ModelRun.batch_id == batch_id))
        }
        if not runs:
            return
        ok, error = True, None
        try:
            _execute(session, runs, config, prep)
        except Exception as exc:  # noqa: BLE001 - 失败状态已由 _execute 落库
            ok, error = False, f"{type(exc).__name__}: {exc}"
            session.rollback()
        # 线程模式不会经过 worker 的 finish_job；不结清任务会永久占用配额（BUG #102）
        from app.models.training_job import TrainingJob
        from app.services import training_jobs

        job = session.scalars(select(TrainingJob).where(TrainingJob.batch_id == batch_id)).first()
        if job is not None:
            training_jobs.finish_job(session, job, ok=ok, error=error)


def start_training(
    session: Session,
    repository: Repository,
    payload: dict,
    *,
    background: bool = False,
) -> dict:
    """创建训练批次；`background=True` 时立即返回，训练在线程内执行。"""
    config = validate_config(
        feature_set=payload.get("feature_set", FeatureSet.KAMEI14.value),
        models=payload.get("models"),
        train_ratio=payload.get("train_ratio", DEFAULT_TRAIN_RATIO),
        epochs=payload.get("epochs"),
        learning_rate=payload.get("learning_rate"),
        hidden=payload.get("hidden"),
        hyperparams=payload.get("hyperparams"),
    )
    if not feature_set_allows(repository.feature_sets or [KAMEI14], config["feature_set"]):
        raise ApiError(
            ErrorCode.TRAIN_CONFIG_INVALID,
            f"特征集 {config['feature_set']} 不在该仓库接入时选择的特征集内",
        )

    # 同一仓库同时只允许一个训练批次：检查 + 建批次必须原子，否则并发请求会看到
    # 同一个空窗期，各自创建一批。单进程内用锁串行化；多进程由运维保证单 worker。
    with _START_LOCK:
        running = session.scalars(
            select(ModelRun)
            .where(ModelRun.repository_id == repository.id)
            .where(ModelRun.status.in_(("PENDING", "RUNNING")))
        ).first()
        if running is not None:
            raise ApiError(
                ErrorCode.REPO_ALREADY_ANALYZING,
                f"该仓库已有训练批次 {running.batch_id} 正在进行",
            )

        # 队列模式与线程模式共用一张任务表；并发上限按账号和全库各算一次
        from app.services import training_jobs

        training_jobs.check_concurrency(session, repository.owner_id)

        prep = _prepare(session, repository, config)

        batch_id = uuid.uuid4().hex
        runs: dict[str, ModelRun] = {}
        for model_type in config["models"]:
            run = ModelRun(
                name=f"{model_type}-{repository.id}-{batch_id[:6]}",
                model_type=model_type,
                feature_set=config["feature_set"],
                repository_id=repository.id,
                batch_id=batch_id,
                config=config,
                status="PENDING",
            )
            session.add(run)
            run.owner_id = repository.owner_id
            runs[model_type] = run
        session.flush()
        training_jobs.enqueue_job(
            session,
            batch_id=batch_id,
            kind="repo",
            owner_id=repository.owner_id,
            repository_id=repository.id,
            payload={"feature_set": config["feature_set"], "models": config["models"]},
        )
        session.commit()

    if background:
        from app.core.config import get_settings

        if get_settings().training_execution == "queue":
            # 交给 `python -m app.offline.train_worker` 领取执行
            return _batch_payload(session, list(runs.values()))
        threading.Thread(target=_run_batch, args=(batch_id, prep, config), daemon=True).start()
        return _batch_payload(session, list(runs.values()))

    _execute(session, runs, config, prep)
    return _batch_payload(session, list(runs.values()))


def _run_comparison(
    batches: dict[str, str],
    preps: dict[str, _TrainingPrep],
    configs: dict[str, dict],
) -> None:
    """后台执行两类特征集训练；任一特征集失败不影响另一侧落状态。"""
    for feature_set, batch_id in batches.items():
        # 每侧独立 session：避免一侧训练事务影响另一侧的 SQLite 连接。
        with SessionLocal() as session:
            runs = {
                run.model_type: run
                for run in session.scalars(select(ModelRun).where(ModelRun.batch_id == batch_id))
            }
            if not runs:
                continue
            try:
                _execute(session, runs, configs[feature_set], preps[feature_set])
            except Exception:  # noqa: BLE001 - _execute 已把失败状态写库
                session.rollback()


def start_comparison(
    session: Session,
    repository: Repository,
    payload: dict,
    *,
    background: bool = False,
) -> dict:
    """在完全相同的提交切分上训练「仅专家」与「专家 + 语义」两类特征集。

    两条特征集只使用**两边都具备特征的提交交集**，避免因为语义缺失导致
    两边样本数不同，进而让 AUC/F1 对比失真。
    """
    models = payload.get("models")
    train_ratio = payload.get("train_ratio", DEFAULT_TRAIN_RATIO)
    hyperparams = payload.get("hyperparams")
    validate_config(
        feature_set=FeatureSet.KAMEI14.value,
        models=models,
        train_ratio=train_ratio,
        epochs=payload.get("epochs"),
        learning_rate=payload.get("learning_rate"),
        hidden=payload.get("hidden"),
        hyperparams=hyperparams,
    )

    expert_samples = _samples_for_feature_set(session, repository, FeatureSet.KAMEI14.value)
    semantic_samples = _samples_for_feature_set(
        session, repository, FeatureSet.KAMEI14_SEMANTIC.value
    )
    if not expert_samples or not semantic_samples:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            "两类特征集对比需要仓库同时具备已标注的专家特征和语义特征",
        )

    semantic_hashes = {sample.commit_hash for sample in semantic_samples}
    common = [sample for sample in expert_samples if sample.commit_hash in semantic_hashes]
    try:
        train, test = split_by_time(common, train_ratio=train_ratio)
    except InsufficientSamplesError as exc:
        raise ApiError(ErrorCode.INSUFFICIENT_LABELED_SAMPLES, str(exc)) from exc
    test_positives = sum(1 for sample in test if sample.label)
    if test_positives < MIN_TEST_POSITIVES:
        raise ApiError(
            ErrorCode.INSUFFICIENT_LABELED_SAMPLES,
            f"两类特征集共同测试集正例只有 {test_positives} 个（门槛 {MIN_TEST_POSITIVES}）",
        )

    running = session.scalars(
        select(ModelRun)
        .where(ModelRun.repository_id == repository.id)
        .where(ModelRun.status.in_(("PENDING", "RUNNING")))
    ).first()
    if running is not None:
        raise ApiError(
            ErrorCode.REPO_ALREADY_ANALYZING,
            f"该仓库已有训练批次 {running.batch_id} 正在进行",
        )

    split_commits = (
        [sample.commit_hash for sample in train],
        [sample.commit_hash for sample in test],
    )
    comparison_id = uuid.uuid4().hex[:12]
    batches: dict[str, str] = {}
    preps: dict[str, _TrainingPrep] = {}
    configs: dict[str, dict] = {}

    for feature_set, label in (
        (FeatureSet.KAMEI14.value, "expert"),
        (FeatureSet.KAMEI14_SEMANTIC.value, "semantic"),
    ):
        config = validate_config(
            feature_set=feature_set,
            models=models,
            train_ratio=train_ratio,
            epochs=payload.get("epochs"),
            learning_rate=payload.get("learning_rate"),
            hidden=payload.get("hidden"),
            hyperparams=hyperparams,
        )
        config["comparison_id"] = comparison_id
        config["comparison_label"] = label
        config["auto_activate"] = False
        prep = _prepare(session, repository, config, split_commits=split_commits)
        batch_id = f"cmp-{comparison_id}-{label}"
        for model_type in config["models"]:
            session.add(
                ModelRun(
                    name=f"{model_type}-{repository.id}-{comparison_id}-{label}",
                    model_type=model_type,
                    feature_set=feature_set,
                    repository_id=repository.id,
                    batch_id=batch_id,
                    config=config,
                    status="PENDING",
                )
            )
        batches[feature_set] = batch_id
        preps[feature_set] = prep
        configs[feature_set] = config

    session.commit()
    if background:
        threading.Thread(
            target=_run_comparison,
            args=(batches, preps, configs),
            daemon=True,
        ).start()
    else:
        _run_comparison(batches, preps, configs)

    return {
        "comparison_id": comparison_id,
        "split": {"train_samples": len(train), "test_samples": len(test)},
        "common_samples": len(common),
        "batches": [
            {"feature_set": feature_set, "batch_id": batch_id}
            for feature_set, batch_id in batches.items()
        ],
    }


def get_comparison(session: Session, comparison_id: str) -> dict:
    """按 comparison_id 返回两条特征集的批次状态。"""
    runs = list(
        session.scalars(
            select(ModelRun)
            .where(ModelRun.batch_id.like(f"cmp-{comparison_id}-%"))
            .order_by(ModelRun.batch_id, ModelRun.id)
        )
    )
    if not runs:
        raise ApiError(ErrorCode.TRAINING_BATCH_NOT_FOUND)
    grouped: dict[str, list[ModelRun]] = {}
    for run in runs:
        grouped.setdefault(run.batch_id, []).append(run)
    return {
        "comparison_id": comparison_id,
        "batches": [_batch_payload(session, grouped[batch_id]) for batch_id in sorted(grouped)],
    }


def recover_interrupted_batches() -> int:
    """启动时把上次中断的批次标记为失败，避免页面一直停在 RUNNING。"""
    with SessionLocal() as session:
        rows = list(
            session.scalars(select(ModelRun).where(ModelRun.status.in_(("PENDING", "RUNNING"))))
        )
        for run in rows:
            run.status = "FAILED"
            run.error = "服务重启，训练中断"
        if rows:
            session.commit()
        return len(rows)


def execute_batch(session: Session, batch_id: str) -> None:
    """按 batch_id 重放一次训练：从数据库恢复配置与仓库，重新准备数据后执行。

    队列模式的执行器用它跑任务；线程模式仍走 `_run_batch`（prep 已在内存里）。
    """
    runs = {
        run.model_type: run
        for run in session.scalars(select(ModelRun).where(ModelRun.batch_id == batch_id))
    }
    if not runs:
        raise RuntimeError(f"批次 {batch_id} 没有模型记录")
    first = next(iter(runs.values()))
    config = first.config or {}
    if first.repository_id is None:
        raise RuntimeError(f"批次 {batch_id} 不支持队列执行（缺少仓库）")
    repository = session.get(Repository, first.repository_id)
    if repository is None:
        raise RuntimeError(f"批次 {batch_id} 的仓库已删除")
    prep = _prepare(session, repository, config)
    _execute(session, runs, config, prep)


def get_batch(session: Session, batch_id: str) -> dict:
    """按 batch_id 返回批次状态；不存在时抛 TRAINING_BATCH_NOT_FOUND。"""
    runs = list(
        session.scalars(select(ModelRun).where(ModelRun.batch_id == batch_id).order_by(ModelRun.id))
    )
    if not runs:
        raise ApiError(ErrorCode.TRAINING_BATCH_NOT_FOUND)
    return _batch_payload(session, runs)
