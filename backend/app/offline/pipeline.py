"""离线分析管线：把解析、标注、特征、样本、训练、预测串成一次可追踪的任务。

口径见本变更 design.md 的 D25 / D26 / D27：

- 步骤按固定顺序执行，可选步骤（语义特征 / 训练 / 预测）由配置控制；
- 每个阶段写入 `repository.stage`，失败时保留失败阶段与已完成阶段的数据；
- 各阶段的写入都走既有幂等路径，重试不产生重复数据。
"""

from __future__ import annotations

import gc
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.feature_sets import (
    KAMEI14,
    SEMANTIC,
    atomic_feature_sets,
    derivation_feature_set,
    feature_set_allows,
)
from app.models.commit import Commit
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import AnalysisStage, Repository, TaskStatus
from app.offline.artifact import load_model, save_model
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN, commit_features_many
from app.offline.inference import predict_and_persist
from app.offline.ingest import parse_and_persist
from app.offline.normalization import bounds_to_config, fit_bounds, scale_for_model, scale_rows
from app.offline.persist import save_features
from app.offline.repo import GitRepo
from app.offline.samples import (
    CommitRecord,
    InsufficientSamplesError,
    Sample,
    assemble_samples,
    split_by_time,
)
from app.offline.semantic import CodeEncoder, extract_semantic_vectors
from app.offline.szz import classify_defect_type, defect_introducing_map
from app.offline.training import TrainingData, train_all, training_data_from_samples
from app.repositories.feature_vector import FeatureVectorRepo
from app.services.locks import repository_lock
from app.services.model_runs import register_default_model
from app.services.thresholds import threshold_for

STAGE_PARSING = "PARSING"
STAGE_LABELING = "LABELING"
STAGE_FEATURES = "FEATURES"
STAGE_SEMANTIC = "SEMANTIC"
STAGE_SAMPLES = "SAMPLES"
STAGE_TRAINING = "TRAINING"
STAGE_PREDICTING = "PREDICTING"

#: 管线内部阶段 → 对外可观测阶段（API-02 与前端按 AnalysisStage 展示文案与百分比）
STAGE_TO_ANALYSIS = {
    STAGE_PARSING: AnalysisStage.PARSE.value,
    STAGE_LABELING: AnalysisStage.LABEL.value,
    STAGE_FEATURES: AnalysisStage.FEATURE.value,
    STAGE_SEMANTIC: AnalysisStage.SEMANTIC.value,
    STAGE_TRAINING: AnalysisStage.TRAIN.value,
    STAGE_PREDICTING: AnalysisStage.PREDICT.value,
}

#: 测试集至少需要的正例数；低于该值时指标不可信，跳过训练
MIN_TEST_POSITIVES = 15

#: 模型产物目录（`.pkl`，已被 .gitignore 忽略）
DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[3] / "data" / "models"

#: 语义向量各维在模型输入中的列名前缀（`s0`…`s767`），与 14 维专家特征不重名
SEMANTIC_FEATURE_PREFIX = "s"

#: LSTM 时序上下文的窗口长度（见 add-commit-history-context 的 D4）
HISTORY_STEPS = 10


def history_windows(
    samples: Sequence[Sample], steps: int = HISTORY_STEPS
) -> dict[str, list[float]]:
    """为每个提交构造前 K 个提交的 14 维特征（不足补零），返回 hash → 扁平窗口。"""
    width = len(ALL_FEATURES)
    recent = [[0.0] * width for _ in range(steps)]
    windows: dict[str, list[float]] = {}
    for sample in samples:
        windows[sample.commit_hash] = [value for row in recent for value in row]
        recent = recent[1:] + [[float(sample.features.get(name, 0.0)) for name in ALL_FEATURES]]
    return windows


def semantic_feature_names(dim: int) -> list[str]:
    """语义向量各维的列名；与专家特征一起构成模型输入的固定列序。"""
    return [f"{SEMANTIC_FEATURE_PREFIX}{index}" for index in range(dim)]


def input_feature_names(feature_set: str, semantic_dim: int | None) -> list[str]:
    """按特征集决定模型输入列序（D12：特征集与模型是两个正交维度）。

    语义特征集下追加语义向量各维；缺少可用语义维度时退回 14 维，
    由调用方决定是否跳过训练/预测，避免拼出与模型不匹配的矩阵。
    """
    if feature_set == FeatureSet.SEMANTIC.value:
        return semantic_feature_names(semantic_dim) if semantic_dim else []
    if feature_set == FeatureSet.KAMEI14_SEMANTIC.value and semantic_dim:
        return [*ALL_FEATURES, *semantic_feature_names(semantic_dim)]
    return list(ALL_FEATURES)


class PipelineCancelled(Exception):
    """用户取消分析任务：保留已写入的数据，不再执行后续阶段。"""


@dataclass
class PipelineConfig:
    """管线开关：可选阶段默认关闭，避免依赖未就绪时整条链路失败。"""

    semantic: bool = False
    """是否允许执行语义特征阶段（具体是否执行由仓库 feature_sets 决定）。"""

    training: bool = False
    prediction: bool = False
    min_samples: int = 10
    feature_set: str = "kamei14"
    models_dir: Path | None = None
    train_only: bool = False
    """只训练/预测，跳过解析、标注与特征计算（复用已入库的特征）。"""

    labeling: bool = True
    """是否执行 SZZ 缺陷标注；仓库选择跳过标注时由 run_pipeline 关闭。"""

    allow_semantic: bool = True
    """本次运行是否允许使用语义编码器；--no-semantic 时为 False。"""

    min_test_positives: int = MIN_TEST_POSITIVES
    """测试集正例数下限；低于该值跳过训练，避免 AUC 失真。"""

    def feature_names(self, semantic_dim: int | None) -> list[str]:
        """本配置下的模型输入列序。"""
        return input_feature_names(self.feature_set, semantic_dim)


@dataclass
class PipelineContext:
    """一次管线执行的上下文，阶段之间通过它传递中间结果。"""

    session: Session
    repository: Repository
    repo_path: Path
    git: GitRepo
    config: PipelineConfig
    encoder: CodeEncoder | None = None
    samples: list[Sample] = field(default_factory=list)
    active_local: ModelRun | None = None
    notes: list[str] = field(default_factory=list)
    semantic_dim: int | None = None

    def commits(self) -> list[Commit]:
        """按提交时间升序返回本仓库的提交。"""
        stmt = (
            select(Commit)
            .where(Commit.repository_id == self.repository.id)
            .order_by(Commit.committed_at)
        )
        return list(self.session.scalars(stmt))


@dataclass(frozen=True)
class PipelineStep:
    """一个管线阶段：阶段名、是否启用、执行体。"""

    name: str
    enabled: bool
    run: Callable[[PipelineContext], None]


@dataclass(frozen=True)
class PipelineResult:
    """一次管线执行的结果摘要。"""

    stages: tuple[str, ...]
    commits: int
    labelled: int
    featured: int
    samples: int
    notes: tuple[str, ...]

    @property
    def completed(self) -> bool:
        """是否走完了全部启用的阶段。"""
        return True


def _report_progress(context: PipelineContext, done: int, total: int | None) -> None:
    """写入完成数与总数并刷新心跳，另一个连接（API）据此算百分比。"""
    repository = context.repository
    repository.progress_done = done
    repository.progress_total = total
    repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
    context.session.commit()


def _parse(context: PipelineContext) -> None:
    parse_and_persist(
        context.session,
        context.repository,
        context.repo_path,
        progress=lambda done, total: _report_progress(context, done, total),
    )


def _label(context: PipelineContext) -> None:
    """SZZ 标注 + 溯源链路落库（B4）。

    一次计算得到「引入提交 → 修复提交集合」，同时回填缺陷类型与每一对链路的
    修复提交信息，供 `/commits/{hash}/szz` 直接查询，不再重复回溯。
    """
    mapping = defect_introducing_map(
        context.git,
        progress=lambda done, total: _report_progress(context, done, total),
        # 只回溯分析窗口（最近 max_commits 个提交）内的修复提交：窗口外的回溯
        # 不可能指向窗口内提交，却会把全历史（ActiveMQ 5656 个修复）都算一遍
        limit=context.repository.max_commits,
    )
    timeline = context.git.timeline()
    by_hash = {info.hash: info for info in timeline}

    fix_details: dict[str, dict] = {}
    for fix_hash in {item for fixes in mapping.values() for item in fixes}:
        info = by_hash.get(fix_hash)
        if info is None:
            continue
        changed = sum(change.changed_lines for change in context.git.changed_files(fix_hash))
        fix_details[fix_hash] = {
            "commit_hash": fix_hash,
            "committed_at": info.committed_at.isoformat(),
            "author": info.author,
            "changed_lines": changed,
        }

    labels = {info.hash: info.hash in mapping for info in timeline}
    for commit in context.commits():
        if commit.commit_hash not in labels:
            continue
        commit.is_defect_introducing = labels[commit.commit_hash]
        info = by_hash.get(commit.commit_hash)
        commit.defect_type = (
            classify_defect_type(info.message) if labels[commit.commit_hash] and info else None
        )
        commit.szz_fix_commits = (
            [fix_details[fix] for fix in sorted(mapping[commit.commit_hash]) if fix in fix_details]
            if labels[commit.commit_hash]
            else None
        )
    context.session.commit()


def _features(context: PipelineContext) -> None:
    """计算 Kamei 14 维特征；已有特征行的提交直接复用（规格 REQ-FE-03：一次计算后复用）。"""
    vectors = FeatureVectorRepo(context.session)
    commits = context.commits()
    total = len(commits)
    _report_progress(context, 0, total)
    missing = [
        commit
        for commit in commits
        if (vector := vectors.get_by_commit(commit.id)) is None
        or any(getattr(vector, column) is None for column in FEATURE_TO_COLUMN.values())
    ]
    completed = total - len(missing)
    batch_size = 100
    for start in range(0, len(missing), batch_size):
        batch = missing[start : start + batch_size]
        features_by_hash = commit_features_many(
            context.git, [commit.commit_hash for commit in batch]
        )
        for commit in batch:
            features = features_by_hash[commit.commit_hash]
            save_features(context.session, commit.id, features)
        completed += len(batch)
        _report_progress(context, completed, total)


def _semantic(context: PipelineContext) -> None:
    if context.encoder is None:
        raise RuntimeError("语义特征阶段已启用，但未提供编码器")
    vectors = FeatureVectorRepo(context.session)
    commits = [
        commit
        for commit in context.commits()
        if (vector := vectors.get_by_commit(commit.id)) is None or not vector.semantic_vector
    ]
    if not commits:
        context.notes.append("语义特征已存在，跳过重复编码")
        return
    _report_progress(context, 0, len(commits))
    # 分段编码：整段一次编码要 4~8 分钟，心跳会过期，前端会误判为「卡死」
    chunk = 200
    truncated = 0
    for start in range(0, len(commits), chunk):
        part = commits[start : start + chunk]
        batch = extract_semantic_vectors(
            context.encoder, context.git, [commit.commit_hash for commit in part]
        )
        for commit in part:
            encoded = batch.vectors[commit.commit_hash]
            # 只写语义向量：14 维已由上一阶段写入，merge 只更新显式赋值的字段
            save_features(context.session, commit.id, {}, semantic_vector=encoded.vector)
        truncated += batch.truncated_count
        _report_progress(context, min(start + chunk, len(commits)), len(commits))
    if truncated:
        context.notes.append(f"{truncated} 条变更文本被截断")
    # 语义编码完成后清掉管线内的编码器引用（CodeBERT 约 600MB），给训练阶段腾内存
    context.encoder = None
    gc.collect()


def _samples(context: PipelineContext) -> None:
    vectors = FeatureVectorRepo(context.session)
    feature_set = context.config.feature_set
    want_kamei = KAMEI14 in atomic_feature_sets(feature_set)
    wants_semantic = SEMANTIC in atomic_feature_sets(feature_set)
    records: list[CommitRecord] = []
    for commit in context.commits():
        vector = vectors.get_by_commit(commit.id)
        features: dict[str, float] | None = None
        if vector is not None:
            if want_kamei and any(
                getattr(vector, column) is None for column in FEATURE_TO_COLUMN.values()
            ):
                features = None
            else:
                features = {}
                if want_kamei:
                    features.update(
                        {
                            name: float(getattr(vector, column))
                            for name, column in FEATURE_TO_COLUMN.items()
                        }
                    )
                if wants_semantic:
                    if not vector.semantic_vector:
                        features = None
                    else:
                        if context.semantic_dim is None:
                            context.semantic_dim = len(vector.semantic_vector)
                        features.update(
                            {
                                name: float(value)
                                for name, value in zip(
                                    semantic_feature_names(len(vector.semantic_vector)),
                                    vector.semantic_vector,
                                    strict=True,
                                )
                            }
                        )
        records.append(
            CommitRecord(
                commit_hash=commit.commit_hash,
                committed_at=commit.committed_at,
                features=features,
                is_defect_introducing=commit.is_defect_introducing,
            )
        )
    samples = assemble_samples(records)
    try:
        split_by_time(samples, min_samples=context.config.min_samples)
    except InsufficientSamplesError as exc:
        context.samples = []
        context.notes.append(str(exc))
        return
    context.samples = samples


def _effort_of(sample: Sample) -> float:
    """工作量口径：新增 + 删除行数（effort-aware 指标的输入）。"""
    return float(sample.features.get("LA", 0.0)) + float(sample.features.get("LD", 0.0))


def _training(context: PipelineContext) -> None:
    """训练全部注册模型、留存测试集打分并登记默认模型（11.7）。

    训练阶段不计算、不写入评估指标（指标由用户在评估页显式评估后落库），
    只在仓库尚无生效模型时登记一个默认模型供预测使用。
    样本不足时按规格「可用样本不足」场景跳过，不把整条任务判为失败。
    """
    if not context.samples:
        context.notes.append("样本不足，跳过模型训练")
        return

    if not feature_set_allows(context.repository.feature_sets, context.config.feature_set):
        raise RuntimeError(f"训练特征集 {context.config.feature_set} 不在仓库选择的特征集内")

    if len({sample.label for sample in context.samples}) < 2:
        context.notes.append("样本只有单一类别，跳过模型训练")
        return

    train, test = split_by_time(context.samples, min_samples=context.config.min_samples)
    test_positives = sum(1 for sample in test if sample.label)
    if test_positives < context.config.min_test_positives:
        # 最近的一批提交往往还没等到「修复提交」，标签被 SZZ 记成 False，
        # 测试集正例过少时 AUC 只反映少数样本的排序，容易虚高（实测出现过 0.94）
        context.notes.append(
            f"测试集正例仅 {test_positives} 个（门槛 {context.config.min_test_positives}），跳过训练以免指标失真"
        )
        return
    feature_names = context.config.feature_names(context.semantic_dim)
    data_train = training_data_from_samples(train, feature_names=feature_names)
    data_test = training_data_from_samples(test, feature_names=feature_names)
    # 区间只用训练集拟合（与独立训练入口同口径），再变换两侧，避免测试集泄漏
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
    windows = history_windows(context.samples)
    history_train = [windows[sample.commit_hash] for sample in train]
    history_test = [windows[sample.commit_hash] for sample in test]
    report = train_all(data_train.features, data_train.labels, history=history_train)
    if not report.models:
        raise RuntimeError("全部模型训练失败")

    effort = [_effort_of(sample) for sample in test]
    models_dir = Path(context.config.models_dir or DEFAULT_MODELS_DIR)
    candidates: list[ModelRun] = []
    unsaved: list[str] = []
    for index, (model_type, model) in enumerate(report.models.items(), start=1):
        scores = model.predict_proba(data_test.features, history=history_test)
        run = ModelRun(
            name=f"{model_type}-{context.repository.id}-{index}",
            model_type=model_type,
            feature_set=context.config.feature_set,
            # 每个仓库独立建模：风险列表与生效模型都按仓库解析
            repository_id=context.repository.id,
            # 模型归属与仓库一致，避免训练出的模型因 owner_id 为空被所有账号看到
            owner_id=context.repository.owner_id,
            # 训练阶段只留存测试集打分（含审查成本），指标由用户显式评估后落库
            test_scores={
                "labels": [int(label) for label in data_test.labels],
                "scores": [float(score) for score in scores],
                "effort": [float(value) for value in effort],
            },
            # 归一化区间供预测阶段复用同一量纲
            config={"normalization": normalization},
        )
        context.session.add(run)
        context.session.commit()
        try:
            save_model(model, models_dir / f"{run.id}.pkl")
        except Exception:  # noqa: BLE001 - 产物无法序列化不应中断整批训练
            unsaved.append(model_type)
        else:
            candidates.append(run)

    if unsaved:
        context.notes.append(
            f"{len(unsaved)} 个模型的产物无法序列化（不参与生效选择）：{'、'.join(unsaved)}"
        )

    # 训练阶段只登记默认模型，不比较 AUC（评估后由 register_best_model 按 AUC 维护）。
    # 本仓库已有生效模型时 register_default_model 保持它不变。
    outcome = register_default_model(context.session, candidates)
    active = outcome.activated
    if active is not None and active.repository_id == context.repository.id:
        context.active_local = active
    context.notes.append(
        f"训练 {len(candidates)} 个模型，默认生效模型：{active.name if active else '无'}"
    )


def _predicting(context: PipelineContext) -> None:
    """用生效模型的产物给全部已算特征的提交打分并落库（11.8）。"""
    models_dir = Path(context.config.models_dir or DEFAULT_MODELS_DIR)
    # 候选按优先级排列：本仓库生效模型 → 本仓库其它生效模型 → 本仓库最新 DONE → 全局模型。
    # 只选用产物文件真实存在的模型：训练时序列化失败仍会留下 DONE 记录，直接加载会中断整条分析。
    ordered: list[ModelRun] = []
    seen: set[int] = set()
    if context.active_local is not None:
        ordered.append(context.active_local)
        seen.add(context.active_local.id)
    local_models = context.session.scalars(
        select(ModelRun)
        .where(ModelRun.repository_id == context.repository.id)
        .where(ModelRun.status == "DONE")
        .where(ModelRun.deleted_at.is_(None))
        .order_by(
            ModelRun.is_active.desc(),
            ModelRun.trained_at.desc(),
            ModelRun.id.desc(),
        )
    )
    for item in local_models:
        if item.id not in seen:
            ordered.append(item)
            seen.add(item.id)
    # A2：本仓库没有可用模型时回退到全局模型（全部仓库样本训练）
    from app.services.global_model import global_model

    fallback = global_model(context.session, owner_id=context.repository.owner_id)
    if fallback is not None and fallback.id not in seen:
        ordered.append(fallback)
        seen.add(fallback.id)

    active = None
    missing_artifacts = 0
    for candidate in ordered:
        artifact = models_dir / f"{candidate.id}.pkl"
        if artifact.exists():
            active = candidate
            break
        missing_artifacts += 1
    if active is None:
        if missing_artifacts:
            context.notes.append(f"{missing_artifacts} 个可用模型的产物文件缺失，跳过预测")
        else:
            context.notes.append("本仓库还没有可用模型，跳过预测")
        return
    if missing_artifacts:
        context.notes.append(f"跳过 {missing_artifacts} 个产物文件缺失的模型，改用 {active.name}")
    artifact = models_dir / f"{active.id}.pkl"
    model = load_model(artifact)

    wants_semantic = active.feature_set in {
        FeatureSet.SEMANTIC.value,
        FeatureSet.KAMEI14_SEMANTIC.value,
    }
    vectors = FeatureVectorRepo(context.session)
    semantic_dim = context.semantic_dim
    if wants_semantic and semantic_dim is None:
        for candidate in context.commits():
            vector = vectors.get_by_commit(candidate.id)
            if vector is not None and vector.semantic_vector:
                semantic_dim = len(vector.semantic_vector)
                break
    if wants_semantic and semantic_dim is None:
        context.notes.append("生效模型使用语义特征集，但本仓库没有语义向量，跳过预测")
        return

    names = input_feature_names(active.feature_set, semantic_dim)
    windows = history_windows(context.samples)
    pad = [0.0] * (HISTORY_STEPS * len(ALL_FEATURES))
    commit_ids: list[int] = []
    features: list[list[float]] = []
    history: list[list[float]] = []
    skipped_missing = 0
    for commit in context.commits():
        vector = vectors.get_by_commit(commit.id)
        if vector is None:
            continue
        if wants_semantic and not vector.semantic_vector:
            continue
        row: list[float] = []
        missing_feature = False
        for name in names:
            column = FEATURE_TO_COLUMN.get(name)
            if column is not None:
                value = getattr(vector, column)
                if value is None:
                    missing_feature = True
                    break
                row.append(float(value))
            else:
                row.append(float(vector.semantic_vector[int(name[1:])]))
        if missing_feature:
            skipped_missing += 1
            continue
        commit_ids.append(commit.id)
        features.append(row)
        history.append(windows.get(commit.commit_hash, pad))
    if skipped_missing:
        context.notes.append(f"{skipped_missing} 条提交缺少特征，未参与预测")
    if not commit_ids:
        context.notes.append("没有可预测的提交")
        return

    # 训练时特征被 min-max 缩放过，推理必须用同一个区间变换；旧模型没有记录区间，
    # 原样返回（等价于当年未做归一化）。
    features = scale_for_model(names, features, active)

    # 每次分析先清掉本仓库的旧预测：历史模型的预测不应该混进统计与列表。
    # 删除与写入放在同一把仓库锁里，避免并发预测互相把对方的行删掉。
    ids = [commit.id for commit in context.commits()]
    threshold = threshold_for(context.repository)
    with repository_lock(context.session, context.repository.id):
        if ids:
            context.session.execute(delete(Prediction).where(Prediction.commit_id.in_(ids)))
        batch = predict_and_persist(
            context.session,
            model,
            active,
            features,
            commit_ids,
            history=history,
            threshold=threshold,
        )
    context.notes.append(f"预测 {batch.predicted} 条提交（按仓库阈值分级）")


def default_steps(config: PipelineConfig) -> list[PipelineStep]:
    """返回固定顺序的步骤列表；未启用的步骤保留在列表中但会被跳过。"""
    atoms = atomic_feature_sets(config.feature_set)
    want_kamei = KAMEI14 in atoms
    return [
        PipelineStep(STAGE_PARSING, not config.train_only, _parse),
        PipelineStep(STAGE_LABELING, not config.train_only and config.labeling, _label),
        PipelineStep(STAGE_FEATURES, not config.train_only and want_kamei, _features),
        PipelineStep(STAGE_SEMANTIC, config.semantic and not config.train_only, _semantic),
        PipelineStep(STAGE_SAMPLES, True, _samples),
        PipelineStep(STAGE_TRAINING, config.training, _training),
        PipelineStep(STAGE_PREDICTING, config.prediction, _predicting),
    ]


def run_pipeline(
    session: Session,
    repository: Repository,
    repo_path: str | Path,
    *,
    config: PipelineConfig | None = None,
    encoder: CodeEncoder | None = None,
) -> PipelineResult:
    """按固定顺序执行一次分析管线（D25）。

    失败时把任务置为 FAILED 并保留失败阶段；已完成阶段的数据不回滚。
    """
    effective = config or PipelineConfig()
    selected = repository.feature_sets or [KAMEI14]
    needs_semantic = SEMANTIC in atomic_feature_sets(selected)
    effective = replace(
        effective,
        feature_set=derivation_feature_set(selected),
        semantic=needs_semantic,
    )
    if repository.skip_labeling and effective.labeling:
        effective = replace(effective, labeling=False)
    if needs_semantic and not effective.train_only:
        if not effective.allow_semantic:
            repository.status = TaskStatus.FAILED.value
            repository.stage = STAGE_TO_ANALYSIS[STAGE_SEMANTIC]
            session.commit()
            raise RuntimeError("仓库选择了语义特征集，但本次运行禁用了语义编码器（--no-semantic）")
        if encoder is None:
            repository.status = TaskStatus.FAILED.value
            repository.stage = STAGE_TO_ANALYSIS[STAGE_SEMANTIC]
            session.commit()
            raise RuntimeError("仓库选择了语义特征集，但语义编码器未初始化")
    context = PipelineContext(
        session=session,
        repository=repository,
        repo_path=Path(repo_path),
        git=GitRepo(repo_path),
        config=effective,
        encoder=encoder,
    )

    repository.status = TaskStatus.RUNNING.value
    repository.stage = STAGE_TO_ANALYSIS[STAGE_PARSING]
    session.commit()

    executed: list[str] = []
    try:
        for step in default_steps(effective):
            if not step.enabled:
                continue
            # 每个阶段开始前检查是否被取消：取消只保留已写入的数据，不再往下跑
            session.refresh(repository)
            if repository.status == TaskStatus.CANCELED.value:
                raise PipelineCancelled
            # 只写有对外含义的阶段：SAMPLES 这类瞬时步骤沿用上一个阶段，
            # 否则库里会残留内部名，前端无法映射成文案
            mapped = STAGE_TO_ANALYSIS.get(step.name)
            if mapped is not None:
                repository.stage = mapped
                repository.progress_done = 0
                repository.progress_total = None
                session.commit()
            executed.append(step.name)
            step.run(context)
    except PipelineCancelled:
        session.rollback()
        repository.stage = None
        repository.status = TaskStatus.CANCELED.value
        session.commit()
        raise
    except Exception:
        session.rollback()
        repository.status = TaskStatus.FAILED.value
        session.commit()
        raise

    # 最后一个阶段执行期间也可能被取消，收尾前再确认一次
    session.refresh(repository)
    if repository.status == TaskStatus.CANCELED.value:
        raise PipelineCancelled

    repository.stage = None
    repository.status = TaskStatus.DONE.value
    session.commit()

    commits = context.commits()
    return PipelineResult(
        stages=tuple(executed),
        commits=len(commits),
        labelled=sum(1 for commit in commits if commit.is_defect_introducing is not None),
        featured=sum(1 for commit in commits if vectors_of(context, commit) is not None),
        samples=len(context.samples),
        notes=tuple(context.notes),
    )


def vectors_of(context: PipelineContext, commit: Commit):  # noqa: ANN201 - 内部辅助
    """返回提交的特征向量（用于结果摘要）。"""
    return FeatureVectorRepo(context.session).get_by_commit(commit.id)
