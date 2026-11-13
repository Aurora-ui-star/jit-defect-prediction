"""模型产物与批量推理测试（任务 6.4 / 6.6）。

- **6.6**：产物保存后可在**不重新训练**的情况下加载，并对样例提交产出确定的概率；
- **6.4**：写入按「提交 + 模型」幂等，重复推理后 prediction 行数不变。

核心链路用固定概率的测试替身验证，因此不依赖机器学习库、CI 也能运行；
另有一条真实 scikit-learn 模型的产物往返用例，缺少依赖时按需跳过。
"""

from __future__ import annotations

import pickle
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun, ModelType
from app.models.prediction import Prediction, RiskLevel
from app.offline import (
    ARTIFACT_SUFFIX,
    CLASSIC_MODELS,
    DefectModel,
    load_model,
    persist_predictions,
    predict_and_persist,
    predict_probabilities,
    save_model,
)
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/lucene"
DIMS = 14


class _FixedModel(DefectModel):
    """固定概率的测试替身：不依赖任何机器学习库，用于验证产物与落库链路。"""

    name = "fixed"
    category = "classic"

    def __init__(self, probabilities: tuple[float, ...] = (0.92, 0.5, 0.09)) -> None:
        self.probabilities = probabilities
        self.fit_calls = 0

    def fit(self, features, labels, *, history=None) -> None:
        self.fit_calls += 1

    def predict_proba(self, features, *, history=None) -> list[float]:
        return [
            self.probabilities[index % len(self.probabilities)] for index in range(len(features))
        ]


def _seed_commits(session: Session, count: int) -> list[Commit]:
    """造一个仓库与若干提交，返回提交列表。"""
    repository = RepositoryRepo(session).upsert(URL)
    base = datetime(2026, 9, 1, 12, 0)
    commits = [
        Commit(
            repository_id=repository.id,
            commit_hash=f"{index + 1:040x}",
            author="dev",
            committed_at=base + timedelta(hours=index),
        )
        for index in range(count)
    ]
    session.add_all(commits)
    session.flush()
    return commits


def _model_run(session: Session) -> ModelRun:
    """造一条模型记录，供预测结果关联。"""
    model = ModelRun(
        name="fixed",
        model_type=ModelType.LOGISTIC.value,
        feature_set=FeatureSet.KAMEI14.value,
        auc=0.8,
    )
    session.add(model)
    session.flush()
    return model


def _prediction_count(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(Prediction)) or 0)


# ------------------------------------------------------------------ 6.6 产物保存与加载


def test_artifact_round_trip_needs_no_retraining(tmp_path) -> None:
    """产物保存后可在不训练的情况下加载，输出概率与保存前逐位一致。"""
    model = _FixedModel((0.92, 0.5, 0.09))
    model.fit([[0.0] * DIMS] * 3, [1, 0, 1])
    before = model.predict_proba([[0.0] * DIMS] * 3)

    path = save_model(model, tmp_path / "baseline")
    restored = load_model(path)
    after = restored.predict_proba([[0.0] * DIMS] * 3)

    assert path.suffix == ARTIFACT_SUFFIX
    assert path.is_file()
    assert after == before
    # 加载不触发训练
    assert getattr(restored, "fit_calls", None) == 1


def test_artifact_suffix_is_appended(tmp_path) -> None:
    """未带后缀时自动补 `.pkl`——与 AGENTS.md 列出的权重后缀一致，已被 .gitignore 忽略。"""
    path = save_model(_FixedModel(), tmp_path / "model")

    assert path.name == f"model{ARTIFACT_SUFFIX}"


def test_missing_artifact_raises(tmp_path) -> None:
    """产物不存在时明确报错，而不是返回半可用对象。"""
    with pytest.raises(FileNotFoundError, match="模型产物不存在"):
        load_model(tmp_path / "nope.pkl")


def test_non_model_artifact_is_rejected(tmp_path) -> None:
    """产物内容不是模型时拒绝加载。"""
    path = tmp_path / "junk.pkl"
    path.write_bytes(pickle.dumps({"not": "a model"}))

    with pytest.raises(TypeError, match="产物不是缺陷预测模型"):
        load_model(path)


# -------------------------------------------------------------------- 6.4 幂等与风险等级


def test_predictions_are_idempotent(session: Session) -> None:
    """同一模型对同一批提交重复推理，prediction 行数不变（6.4）。"""
    commits = _seed_commits(session, 3)
    model_run = _model_run(session)
    rows = [
        (commit.id, probability)
        for commit, probability in zip(commits, (0.92, 0.5, 0.09), strict=True)
    ]

    first = persist_predictions(session, model_run, rows)
    count_after_first = _prediction_count(session)
    second = persist_predictions(session, model_run, rows)

    assert first.created == 3
    assert first.updated == 0
    assert second.created == 0
    assert second.updated == 3
    assert _prediction_count(session) == count_after_first == 3


def test_risk_level_is_derived_from_probability(session: Session) -> None:
    """缺陷结论由概率与阈值派生：≥0.5 有缺陷，<0.5 无缺陷。"""
    commits = _seed_commits(session, 4)
    model_run = _model_run(session)

    persist_predictions(
        session,
        model_run,
        [
            (commit.id, probability)
            for commit, probability in zip(commits, (0.92, 0.5, 0.49, 0.09), strict=True)
        ],
    )

    levels = list(session.scalars(select(Prediction.risk_level).order_by(Prediction.commit_id)))
    assert levels == [
        RiskLevel.HIGH.value,
        RiskLevel.HIGH.value,
        RiskLevel.LOW.value,
        RiskLevel.LOW.value,
    ]


def test_predict_and_persist_uses_loaded_model(session: Session, tmp_path) -> None:
    """产物加载 → 批量推理 → 落库的完整链路。"""
    commits = _seed_commits(session, 3)
    model_run = _model_run(session)
    features = [[0.0] * DIMS] * 3

    model = _FixedModel((0.9, 0.4, 0.1))
    restored = load_model(save_model(model, tmp_path / "m"))

    batch = predict_and_persist(
        session,
        restored,
        model_run,
        features,
        [commit.id for commit in commits],
    )

    assert batch.predicted == 3
    assert batch.created == 3
    probabilities = list(
        session.scalars(select(Prediction.risk_probability).order_by(Prediction.commit_id))
    )
    assert probabilities == [0.9, 0.4, 0.1]


def test_mismatched_feature_and_commit_counts_are_rejected(session: Session) -> None:
    """特征行数与提交数不一致时直接报错，避免静默错配。"""
    commits = _seed_commits(session, 2)
    model_run = _model_run(session)

    with pytest.raises(ValueError, match="不一致"):
        predict_and_persist(
            session,
            _FixedModel(),
            model_run,
            [[0.0] * DIMS],
            [commit.id for commit in commits],
        )


def test_out_of_range_probability_is_rejected() -> None:
    """概率越界时报错而不是截断——截断会掩盖模型实现的问题。"""
    with pytest.raises(ValueError, match="越界概率"):
        predict_probabilities(_FixedModel((1.5,)), [[0.0] * DIMS])


# ------------------------------------------------------------------ 真实模型产物的往返验证


def test_real_sklearn_artifact_round_trip(tmp_path) -> None:
    """用真实 scikit-learn 模型验证产物往返；缺少机器学习依赖时跳过。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    numpy = pytest.importorskip("numpy", reason='需要机器学习依赖：pip install -e ".[ml]"')

    rng = numpy.random.default_rng(20261022)
    positive = rng.normal(loc=1.0, scale=0.5, size=(20, DIMS))
    negative = rng.normal(loc=-1.0, scale=0.5, size=(20, DIMS))
    features = numpy.vstack([positive, negative]).tolist()
    labels = [1] * 20 + [0] * 20

    model = CLASSIC_MODELS[ModelType.LOGISTIC.value]()
    model.fit(features, labels)
    before = model.predict_proba(features)

    restored = load_model(save_model(model, tmp_path / "logistic"))
    after = restored.predict_proba(features)

    assert after == pytest.approx(before)
