"""仅代码语义特征集（semantic）的训练与预测测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import RepositoryRepo
from app.services import training_batches
from app.services.model_evaluation import evaluate_model


@pytest.fixture()
def background_session(engine, monkeypatch):
    """让后台训练线程与测试使用同一个数据库。"""
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(training_batches, "SessionLocal", factory)
    return factory


_FEATURE_COLUMNS = [
    "f1_ns",
    "f2_nd",
    "f3_nf",
    "f4_entropy",
    "f5_la",
    "f6_ld",
    "f7_lt",
    "f8_fix",
    "f9_ndev",
    "f10_age",
    "f11_sexp",
    "f12_rexp",
    "f13_exp",
    "f14_nuc",
]


class _FakeSemanticModel:
    def predict_proba(self, features, *, history=None):
        return [0.8 for _ in features]


def _seed_repository(
    session: Session,
    *,
    count: int = 200,
    url: str = "https://github.com/demo/semantic-only",
) -> Repository:
    repository = Repository(url=url)
    session.add(repository)
    session.flush()
    base = datetime(2025, 1, 1)
    for index in range(count):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{7000 + index:040x}",
            author=f"dev{index % 5}",
            committed_at=base + timedelta(hours=index),
            is_defect_introducing=index % 2 == 0,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                feature_set=FeatureSet.KAMEI14_SEMANTIC.value,
                semantic_vector=[0.1 + (index % 5) / 10, 0.2, 0.3, 0.4],
                f1_ns=index % 5,
                f2_nd=index % 3,
                f3_nf=index % 4,
                f4_entropy=0.1 + (index % 9) / 10,
                f5_la=index % 8,
                f6_ld=index % 6,
                f7_lt=index * 2,
                f8_fix=index % 2 == 0,
                f9_ndev=index % 5,
                f10_age=float(index % 20),
                f11_sexp=0.1 + (index % 7) / 20,
                f12_rexp=0.05 + (index % 4) / 20,
                f13_exp=0.3 + (index % 6) / 10,
                f14_nuc=index % 4,
            )
        )
    session.commit()
    return repository


def test_train_with_semantic_only_feature_set(session, tmp_path, monkeypatch) -> None:
    """同步跑训练批次，避免后台线程与测试连接竞争导致不稳定。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    batch = training_batches.start_training(
        session,
        repository,
        {"feature_set": "semantic", "models": ["logistic"], "train_ratio": 0.8},
        background=False,
    )

    assert batch["status"] == "DONE", batch
    assert batch["config"]["feature_set"] == "semantic"

    session.expire_all()
    model = session.query(ModelRun).filter_by(batch_id=batch["batch_id"]).one()
    assert model.feature_set == "semantic"
    # 训练只产出模型，指标要显式评估后才有
    assert model.auc is None
    assert model.evaluated_at is None

    # 本用例直接调服务层，没有 client，用同一层的评估函数
    evaluated = evaluate_model(session, model)
    assert evaluated["metrics"]["auc"] is not None


def test_semantic_only_prediction(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session, count=20)
    model = ModelRun(
        name="semantic-logistic",
        model_type="logistic",
        feature_set="semantic",
        repository_id=repository.id,
        auc=0.7,
    )
    session.add(model)
    session.commit()
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_run.load_model", lambda path: _FakeSemanticModel())

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": repository.id},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["predicted"] == 20
    session.expire_all()
    assert session.query(Prediction).filter_by(model_run_id=model.id).count() == 20


def test_attribution_uses_semantic_columns_only(session: Session) -> None:
    """仅语义模型的解释输入只含 s0..sN，不能把 14 维专家列误当成语义列。"""
    from app.api.v1.endpoints.predictions import _attribution_row, _feature_names_for

    repository = _seed_repository(session, count=2)
    commit = session.query(Commit).filter_by(repository_id=repository.id).first()
    vector = session.query(FeatureVector).filter_by(commit_id=commit.id).one()
    commit.is_defect_introducing = True
    session.commit()
    model = ModelRun(
        name="semantic-explain",
        model_type="logistic",
        feature_set="semantic",
        repository_id=repository.id,
    )
    session.add(model)
    session.commit()

    names = _feature_names_for(model, vector)
    row = _attribution_row(names, vector)

    assert names == ["s0", "s1", "s2", "s3"]
    assert row == [0.1, 0.2, 0.3, 0.4]


def test_attribution_requires_semantic_vector(session: Session) -> None:
    from app.api.v1.endpoints.predictions import _feature_names_for

    repository = _seed_repository(session, count=1)
    commit = session.query(Commit).filter_by(repository_id=repository.id).first()
    vector = session.query(FeatureVector).filter_by(commit_id=commit.id).one()
    vector.semantic_vector = None
    session.commit()
    model = ModelRun(
        name="semantic-explain-missing",
        model_type="logistic",
        feature_set="semantic",
        repository_id=repository.id,
    )

    with pytest.raises(ValueError, match="没有语义向量"):
        _feature_names_for(model, vector)


def test_train_global_model_with_semantic_only(session, tmp_path, monkeypatch) -> None:
    """全局模型也要支持仅语义特征集。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    _seed_repository(session, count=80, url="https://github.com/demo/semantic-global-a")
    _seed_repository(session, count=80, url="https://github.com/demo/semantic-global-b")

    from app.services.global_model import train_global_model

    result = train_global_model(
        session,
        {"feature_set": "semantic", "models": ["logistic"], "train_ratio": 0.8},
    )

    assert result["feature_set"] == "semantic"
    assert result["is_active"] is True


def test_semantic_only_requires_semantic_vectors(session: Session) -> None:
    """只有 14 维、没有语义向量的样本不能进入仅语义训练。"""
    from app.services.training_batches import _sample_from_row

    repository = RepositoryRepo(session).upsert("https://github.com/demo/no-semantic")
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="e" * 40,
        author="alice",
        committed_at=datetime(2026, 3, 1),
        is_defect_introducing=True,
    )
    session.add(commit)
    session.flush()
    vector = FeatureVector(
        commit_id=commit.id,
        feature_set=FeatureSet.KAMEI14.value,
        **dict.fromkeys(_FEATURE_COLUMNS, 1.0),
    )
    session.add(vector)
    session.commit()

    assert _sample_from_row(vector, commit, with_semantic=True) is None
    assert _sample_from_row(vector, commit, with_semantic=False) is not None
