"""A6 跨仓库预测接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import RepositoryRepo


class _FakeModel:
    """避免测试依赖 sklearn / torch，只验证预测编排逻辑。"""

    name = "fake"
    category = "classic"

    def predict_proba(self, features, *, history=None):
        return [0.9 for _ in features]


def _seed_repo(session: Session, url: str, *, count: int = 3) -> Repository:
    repository = RepositoryRepo(session).upsert(url)
    session.commit()
    for index in range(count):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040x}",
            author="alice",
            committed_at=datetime(2026, 1, 1 + index),
        )
        session.add(commit)
        session.flush()
        session.add(FeatureVector(commit_id=commit.id))
    session.commit()
    return repository


def _model(session: Session, repository_id: int | None) -> ModelRun:
    model = ModelRun(
        name="logistic-source",
        model_type="logistic",
        repository_id=repository_id,
        auc=0.8,
    )
    session.add(model)
    session.commit()
    return model


def test_cross_repo_prediction_records_source(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    source = _seed_repo(session, "https://github.com/apache/activemq")
    target = _seed_repo(session, "https://github.com/apache/flink")
    model = _model(session, source.id)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_run.load_model", lambda path: _FakeModel())

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": target.id},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["model_scope"] == "cross"
    assert data["model_source_repository_id"] == source.id
    assert data["predicted"] == 3
    predictions = session.query(Prediction).filter_by(model_run_id=model.id).all()
    assert len(predictions) == 3


def test_dataset_model_prediction_keeps_dataset_scope(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """数据集模型（repository_id 为空 + config.scope=dataset）不能被标成全局模型。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    target = _seed_repo(session, "https://github.com/apache/flink")
    model = ModelRun(
        name="dataset-logistic",
        model_type="logistic",
        repository_id=None,
        config={"scope": "dataset", "dataset_key": "upload-demo"},
        auc=0.8,
    )
    session.add(model)
    session.commit()
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_run.load_model", lambda path: _FakeModel())

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": target.id},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["model_scope"] == "dataset"


def test_prediction_skips_missing_feature(client, session: Session, tmp_path, monkeypatch) -> None:
    """缺特征的提交不能被当作 0 输入，应跳过并计入 skipped。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repo(session, "https://github.com/apache/missing-feature", count=3)
    model = _model(session, repository.id)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_run.load_model", lambda path: _FakeModel())

    vector = session.query(FeatureVector).filter_by(commit_id=1).one()
    vector.f5_la = None
    session.commit()

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": repository.id},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["predicted"] == 2
    assert data["skipped"] == 1


def test_feature_set_mismatch_is_rejected(client, session: Session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    source = _seed_repo(session, "https://github.com/apache/activemq")
    target = _seed_repo(session, "https://github.com/apache/flink")
    model = ModelRun(
        name="dnn-semantic",
        model_type="dnn",
        repository_id=source.id,
        feature_set="kamei14+semantic",
    )
    session.add(model)
    session.commit()
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": target.id},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "FEATURE_SET_MISMATCH"


def test_model_artifact_missing(client, session: Session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    source = _seed_repo(session, "https://github.com/apache/activemq")
    target = _seed_repo(session, "https://github.com/apache/flink")
    model = _model(session, source.id)

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": target.id},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"


def test_unknown_model_or_repository(client, session: Session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repo(session, "https://github.com/apache/activemq")

    missing_model = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": 9999, "repository_id": repository.id},
    )
    assert missing_model.status_code == 404
    assert missing_model.json()["code"] == "MODEL_RUN_NOT_FOUND"

    model = _model(session, repository.id)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    missing_repo = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": 9999},
    )
    assert missing_repo.status_code == 404
    assert missing_repo.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_prediction_runs_on_unlabeled_repository(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """跳过 SZZ 标注的仓库没有任何标签，也能用已有模型预测。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    target = _seed_repo(session, "https://github.com/apache/unlabeled")
    target.skip_labeling = True
    session.commit()
    model = _model(session, None)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_run.load_model", lambda path: _FakeModel())

    response = client.post(
        "/api/v1/predictions/run",
        json={"model_run_id": model.id, "repository_id": target.id},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["predicted"] == 3
    assert session.query(Prediction).filter_by(model_run_id=model.id).count() == 3
