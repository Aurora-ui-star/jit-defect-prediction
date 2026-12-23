"""数据集模型作用域与样本读取的单元测试。"""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.offline.features import ALL_FEATURES
from app.services import dataset_model as dataset_model_module
from app.services.dataset_model import _dataset_samples, start_dataset_training
from app.services.model_scope import batch_id_of, dataset_key_of, scope_of


def _model(**overrides: object) -> ModelRun:
    payload: dict[str, object] = {
        "name": "m",
        "model_type": "logistic",
        "feature_set": FeatureSet.KAMEI14.value,
    }
    payload.update(overrides)
    return ModelRun(**payload)


def test_scope_of_distinguishes_three_kinds() -> None:
    assert scope_of(_model(repository_id=3)) == "repo"
    assert scope_of(_model(config={"scope": "dataset", "dataset_key": "k"})) == "dataset"
    # 历史数据集模型没有 scope，只能靠 dataset_id / data_source 推断
    assert scope_of(_model(config={"dataset_id": 1})) == "dataset"
    assert scope_of(_model(config={"data_source": "public_dataset"})) == "dataset"
    assert scope_of(_model()) == "global"


def test_dataset_key_and_batch_id_are_optional() -> None:
    dataset_model = _model(config={"scope": "dataset", "dataset_key": "kamei"}, batch_id="b1")
    assert dataset_key_of(dataset_model) == "kamei"
    assert batch_id_of(dataset_model) == "b1"

    plain = _model()
    assert dataset_key_of(plain) is None
    assert batch_id_of(plain) is None


def test_dataset_samples_requires_stored_rows(session: Session) -> None:
    """没有样本明细的数据集无法独立训练，要明确抛错而不是静默返回空。"""
    dataset = Dataset(
        dataset_key="upload-000000000000",
        name="只有两列的上传数据集",
        source_url="https://example.com",
        label_scheme="is_defect_introducing",
        sample_count=10,
    )
    session.add(dataset)
    session.flush()

    with pytest.raises(ApiError) as excinfo:
        _dataset_samples(session, dataset)

    assert excinfo.value.code == ErrorCode.DATASET_FEATURES_MISSING


def test_start_dataset_training_assigns_request_owner(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """内置/公开数据集本身没有 owner，训练出的模型要归属发起训练的账号。"""
    from datetime import UTC, datetime, timedelta

    dataset = Dataset(
        dataset_key="owner-check",
        name="无主内置数据集",
        source_url="builtin://owner-check",
        label_scheme="is_defect_introducing",
        sample_count=160,
        owner_id=None,
    )
    session.add(dataset)
    session.flush()
    start = datetime(2026, 1, 1, tzinfo=UTC).replace(tzinfo=None)
    for index in range(160):
        session.add(
            DatasetSample(
                dataset_id=dataset.id,
                commit_hash=f"{index:040d}",
                is_defect_introducing=index % 2 == 0,
                committed_at=start + timedelta(days=index),
                features={name: float(index % 5) for name in ALL_FEATURES},
            )
        )
    session.commit()

    class _NoopThread:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def start(self) -> None:
            pass

    monkeypatch.setattr(dataset_model_module.threading, "Thread", _NoopThread)

    result = start_dataset_training(
        session,
        {"dataset_id": dataset.id, "models": ["logistic"]},
        owner_id=7,
    )

    runs = session.query(ModelRun).filter(ModelRun.batch_id == result["batch_id"]).all()
    assert runs
    assert all(run.owner_id == 7 for run in runs)
    assert all(run.deleted_at is None for run in runs)


def test_start_dataset_training_rejects_non_expert_feature_set(session: Session) -> None:
    """公开数据集只有 14 维专家特征，要求语义或组合特征集必须明确报错。"""
    dataset = Dataset(
        dataset_key="expert-only",
        name="只有 14 维的数据集",
        source_url="builtin://expert-only",
        label_scheme="is_defect_introducing",
        sample_count=10,
    )
    session.add(dataset)
    session.flush()

    for feature_set in (FeatureSet.SEMANTIC.value, FeatureSet.KAMEI14_SEMANTIC.value):
        with pytest.raises(ApiError) as excinfo:
            start_dataset_training(
                session,
                {"dataset_id": dataset.id, "models": ["logistic"], "feature_set": feature_set},
                owner_id=7,
            )
        assert excinfo.value.code == ErrorCode.TRAIN_CONFIG_INVALID
        assert feature_set in excinfo.value.message
