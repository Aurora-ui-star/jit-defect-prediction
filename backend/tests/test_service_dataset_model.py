"""数据集模型作用域与样本读取的单元测试。"""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.services.dataset_model import _dataset_samples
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
