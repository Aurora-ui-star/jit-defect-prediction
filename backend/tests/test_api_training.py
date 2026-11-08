"""A1 训练批次接口测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureVector
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"
SAMPLES = 150


def _seed_repository(session: Session, *, labeled: bool = True) -> Repository:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    base = datetime(2025, 1, 1)
    for index in range(SAMPLES):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040x}",
            author=f"dev{index % 7}",
            committed_at=base + timedelta(days=index),
            lines_added=index % 10,
            lines_deleted=index % 5,
            is_defect_introducing=(index % 2 == 0) if labeled else None,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                f1_ns=index % 5,
                f2_nd=index % 4,
                f3_nf=index % 3,
                f4_entropy=0.1 + (index % 10) / 10,
                f5_la=index % 10,
                f6_ld=index % 7,
                f7_lt=index * 3,
                f8_fix=index % 2 == 0,
                f9_ndev=index % 6,
                f10_age=float(index % 30),
                f11_sexp=0.1 + (index % 9) / 20,
                f12_rexp=0.05 + (index % 5) / 20,
                f13_exp=0.3 + (index % 7) / 10,
                f14_nuc=index % 5,
            )
        )
    session.commit()
    return repository


def test_train_single_model_returns_done_batch(client, session, tmp_path, monkeypatch) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "train_ratio": 0.8},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "DONE", data
    assert data["split"]["train_samples"] == 120
    assert data["split"]["test_samples"] == 30
    model = data["models"][0]
    assert model["key"] == "logistic"
    assert model["status"] == "DONE"
    assert model["metrics"]["auc"] is not None
    assert model["history"] == []
    run_id = model["model_run_id"]

    batch = client.get(f"/api/v1/training-batches/{data['batch_id']}").json()["data"]
    assert batch["batch_id"] == data["batch_id"]
    assert batch["models"][0]["model_run_id"] == run_id
    assert any(tmp_path.glob("*.pkl"))


def test_train_rejects_invalid_ratio(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "train_ratio": 0.95},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "TRAIN_CONFIG_INVALID"


def test_train_rejects_unknown_model(client, session) -> None:
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["magic_net"]},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "TRAIN_CONFIG_INVALID"


def test_train_without_labeled_samples(client, session) -> None:
    repository = _seed_repository(session, labeled=False)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"]},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INSUFFICIENT_LABELED_SAMPLES"


def test_train_unknown_repository(client) -> None:
    response = client.post("/api/v1/repositories/9999/train", json={"models": ["logistic"]})

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_train_with_unknown_dataset(client, session) -> None:
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "dataset_id": 9999},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "DATASET_NOT_FOUND"


def test_train_with_unmatched_dataset(client, session) -> None:
    repository = _seed_repository(session)
    dataset = Dataset(dataset_key="upload-demo", name="Demo")
    session.add(dataset)
    session.flush()
    session.add(DatasetSample(dataset_id=dataset.id, commit_hash="f" * 40))
    session.commit()

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "dataset_id": dataset.id},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INSUFFICIENT_LABELED_SAMPLES"


def test_batch_not_found(client) -> None:
    response = client.get("/api/v1/training-batches/not-exist")

    assert response.status_code == 404
    assert response.json()["code"] == "TRAINING_BATCH_NOT_FOUND"
