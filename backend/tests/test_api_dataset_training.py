"""公开数据集基准训练：用数据集自带的 14 维特征训练模型。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FEATURE_NAMES
from app.models.model_run import ModelRun
from app.services import training_batches
from app.services.training_batches import start_dataset_training


@pytest.fixture()
def background_session(engine, monkeypatch):
    """让后台训练线程与测试使用同一个数据库。"""
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(training_batches, "SessionLocal", factory)
    return factory


def _features(index: int) -> dict[str, float]:
    """构造 14 维特征；让标签与 NS 正相关，模型才能学到东西。"""
    base = float(index % 17)
    return {name: base + position for position, name in enumerate(FEATURE_NAMES)}


def _dataset(session: Session, *, size: int = 200, missing: bool = False) -> Dataset:
    dataset = Dataset(
        dataset_key="benchmark-demo",
        name="基准数据集",
        label_scheme="is_buggy",
        sample_count=size,
        rows_total=size,
        rows_duplicate=0,
        rows_invalid=0,
        positives=size // 2,
        quality_note="测试数据",
    )
    session.add(dataset)
    session.flush()
    start = datetime(2020, 1, 1)
    for index in range(size):
        # 偶数下标为高 NS（正例），奇数下标为低 NS（负例）。
        label = index % 2 == 0
        features = _features(index)
        if label:
            features["f1_ns"] += 50
        if missing and index % 10 == 0:
            features["f14_nuc"] = None
        session.add(
            DatasetSample(
                dataset_id=dataset.id,
                commit_hash=f"bench-{index}",
                is_defect_introducing=label,
                source_project="demo",
                committed_at=start + timedelta(days=index),
                features=features,
            )
        )
    session.commit()
    return dataset


def test_start_dataset_training_records_benchmark_model(
    session: Session, tmp_path, monkeypatch
) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    dataset = _dataset(session, size=200)

    batch = start_dataset_training(
        session,
        dataset,
        {
            "models": ["logistic"],
            "train_ratio": 0.8,
            "projects": ["demo"],
            "promote_to_global": True,
        },
        background=False,
    )

    assert batch["status"] == "DONE"
    assert batch["config"]["data_source"] == "public_dataset"
    assert batch["config"]["dataset_id"] == dataset.id
    assert batch["config"]["split"] == {"train_samples": 160, "test_samples": 40}
    assert batch["models"][0]["metrics"]["auc"] is not None

    run = session.scalars(select(ModelRun)).one()
    assert run.repository_id is None
    assert run.status == "DONE"
    assert run.config is not None
    assert run.config["data_source"] == "public_dataset"
    assert run.test_scores is not None
    assert run.is_active is True


def test_dataset_training_endpoint_returns_batch(
    client, session: Session, tmp_path, monkeypatch, background_session
) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    dataset = _dataset(session, size=200)

    response = client.post(
        f"/api/v1/datasets/{dataset.id}/train",
        json={"models": ["logistic"], "train_ratio": 0.8, "projects": ["demo"]},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["batch_id"]
    assert data["status"] in {"PENDING", "RUNNING", "DONE"}
    assert data["repository_id"] is None
    assert data["config"]["data_source"] == "public_dataset"


def test_dataset_training_supports_imputation_standardization_and_selection(
    session: Session, tmp_path, monkeypatch
) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    dataset = _dataset(session, size=200, missing=True)

    batch = start_dataset_training(
        session,
        dataset,
        {
            "models": ["logistic"],
            "train_ratio": 0.8,
            "missing_strategy": "median",
            "scaling": "standardize",
            "feature_selection": "variance",
            "feature_keep": 5,
        },
        background=False,
    )

    assert batch["status"] == "DONE"
    assert batch["config"]["imputed_cells"] > 0
    assert batch["config"]["normalization"]["method"] == "z-score"
    assert len(batch["config"]["selected_features"]) == 5
    assert batch["models"][0]["metrics"]["auc"] is not None
