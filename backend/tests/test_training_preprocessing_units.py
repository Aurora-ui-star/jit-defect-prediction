"""训练预处理与标准化的纯函数测试（不依赖 sklearn / torch）。"""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureVector
from app.models.repository import Repository
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN
from app.offline.normalization import (
    fit_standardizer,
    scale_for_model,
    standardize_rows,
    standardizer_from_config,
    standardizer_to_config,
)
from app.offline.pipeline import history_windows
from app.offline.samples import Sample
from app.services.training_batches import (
    _prepare,
    _prepare_from_dataset,
    _raw_features,
    _samples_with_missing,
    _select_features,
    validate_config,
)


def _vector(**overrides: object) -> SimpleNamespace:
    values = {column: float(index) for index, column in enumerate(FEATURE_TO_COLUMN.values())}
    values.update(overrides)
    return SimpleNamespace(**values, semantic_vector=None)


def _candidate(
    hash_value: str, label: bool, *, missing: bool = False
) -> tuple[str, datetime, bool, dict[str, float | None]]:
    raw = {name: float(index) for index, name in enumerate(ALL_FEATURES)}
    if missing:
        raw["NS"] = None
    return hash_value, datetime(2026, 1, 1), label, raw


def test_raw_features_returns_none_for_missing_semantic() -> None:
    vector = _vector()
    assert _raw_features(vector, with_semantic=False) is not None
    assert _raw_features(vector, with_semantic=True) is None


def test_samples_with_missing_drop_zero_median_mean() -> None:
    candidates = [
        _candidate("a", True, missing=True),
        _candidate("b", False),
        _candidate("c", True),
    ]
    candidates[2][3]["NS"] = 2.0

    dropped, imputed = _samples_with_missing(candidates, "drop")
    assert [sample.commit_hash for sample in dropped] == ["b", "c"]
    assert imputed == 0

    zero, zero_count = _samples_with_missing(candidates, "zero")
    assert zero[0].features["NS"] == 0.0
    assert zero_count == 1

    median_samples, median_count = _samples_with_missing(candidates, "median")
    assert median_samples[0].features["NS"] == pytest.approx(1.0)
    assert median_count == 1

    mean_samples, mean_count = _samples_with_missing(candidates, "mean")
    assert mean_samples[0].features["NS"] == pytest.approx(1.0)
    assert mean_count == 1


def test_samples_with_missing_handles_empty_input() -> None:
    assert _samples_with_missing([], "median") == ([], 0)


def test_select_features_keeps_top_variance_and_semantic() -> None:
    samples = [
        Sample(
            commit_hash=f"h{index}",
            committed_at=datetime(2026, 1, 1),
            features={**{name: float(index) for name in ALL_FEATURES}, "s0": float(index)},
            label=index % 2 == 0,
        )
        for index in range(3)
    ]

    selected = _select_features(samples, [*ALL_FEATURES, "s0"], keep=2)

    assert len([name for name in selected if not name.startswith("s")]) == 2
    assert "s0" in selected


def test_validate_config_accepts_new_preprocessing_options() -> None:
    config = validate_config(
        feature_set="kamei14",
        models=["logistic"],
        train_ratio=0.8,
        missing_strategy="median",
        scaling="standardize",
        feature_selection="variance",
        feature_keep=5,
    )

    assert config["missing_strategy"] == "median"
    assert config["scaling"] == "standardize"
    assert config["feature_selection"] == "variance"
    assert config["feature_keep"] == 5


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"missing_strategy": "unknown"}, "missing_strategy"),
        ({"scaling": "unknown"}, "scaling"),
        ({"feature_selection": "unknown"}, "feature_selection"),
        ({"feature_keep": 0}, "feature_keep"),
    ],
)
def test_validate_config_rejects_invalid_preprocessing(overrides: dict, message: str) -> None:
    base = {
        "feature_set": "kamei14",
        "models": ["logistic"],
        "train_ratio": 0.8,
    }
    base.update(overrides)

    with pytest.raises(ApiError) as error:
        validate_config(**base)

    assert error.value.code is ErrorCode.TRAIN_CONFIG_INVALID
    assert message in error.value.message


def test_standardizer_roundtrip_and_scaling() -> None:
    features = [[1.0, 10.0], [2.0, 20.0], [3.0, 30.0]]
    names = ["NS", "ND"]

    stats = fit_standardizer(names, features)
    scaled = standardize_rows(names, features, stats)

    assert stats["NS"] == pytest.approx((2.0, pytest.approx(0.81649658)))
    assert sum(row[0] for row in scaled) == pytest.approx(0.0)

    config = {"normalization": {"method": "z-score", **standardizer_to_config(stats)}}
    restored = standardizer_from_config(config)
    assert restored is not None
    assert restored["ND"][0] == pytest.approx(20.0)

    model_run = SimpleNamespace(config=config)
    transformed = scale_for_model(names, features, model_run)
    assert transformed == scaled


def test_standardizer_handles_empty_and_constant_columns() -> None:
    stats = fit_standardizer(["A", "B"], [[], [1.0, 2.0], [1.0, 2.0]])
    assert stats["A"] == (1.0, 1.0)
    assert stats["B"] == (2.0, 1.0)
    assert fit_standardizer(["A"], [[], []])["A"] == (0.0, 1.0)

    scaled = standardize_rows(["A", "B"], [[1.0, 2.0]], stats)
    assert scaled[0][0] == pytest.approx(0.0)
    assert scaled[0][1] == pytest.approx(0.0)
    assert standardizer_from_config(None) is None
    assert standardizer_from_config({}) is None


def test_history_windows_accepts_selected_features() -> None:
    samples = [
        Sample(
            commit_hash="a",
            committed_at=datetime(2026, 1, 1),
            features={"NS": 1.0, "ND": 2.0},
            label=True,
        ),
        Sample(
            commit_hash="b",
            committed_at=datetime(2026, 1, 2),
            features={"NS": 3.0, "ND": 4.0},
            label=False,
        ),
    ]

    windows = history_windows(samples, steps=1, feature_names=["NS"])

    assert windows["a"] == [0.0]
    assert windows["b"] == [1.0]


def _config(**overrides: object) -> dict:
    values = {
        "feature_set": "kamei14",
        "models": ["logistic"],
        "train_ratio": 0.8,
        "missing_strategy": "median",
        "scaling": "standardize",
        "feature_selection": "variance",
        "feature_keep": 5,
    }
    values.update(overrides)
    return validate_config(**values)


def test_prepare_from_dataset_applies_preprocessing(session) -> None:
    dataset = Dataset(
        dataset_key="prep-demo",
        name="预处理数据集",
        sample_count=160,
        rows_total=160,
        positives=80,
    )
    session.add(dataset)
    session.flush()
    for index in range(160):
        features = {
            column: float(index + position)
            for position, column in enumerate(FEATURE_TO_COLUMN.values())
        }
        if index % 10 == 0:
            features["f14_nuc"] = None
        session.add(
            DatasetSample(
                dataset_id=dataset.id,
                commit_hash=f"prep-{index}",
                is_defect_introducing=index % 2 == 0,
                source_project="demo",
                committed_at=datetime(2026, 1, 1).replace(day=1 + index % 28),
                features=features,
            )
        )
    session.commit()

    prep = _prepare_from_dataset(session, dataset, _config())

    assert prep.config["imputed_cells"] > 0
    assert len(prep.feature_names) == 5
    assert prep.config["normalization"]["method"] == "z-score"
    assert len(prep.data_train) + len(prep.data_test) == 160


def test_prepare_repository_applies_preprocessing(session) -> None:
    repository = Repository(url="https://github.com/apache/prep-demo", status="DONE")
    session.add(repository)
    session.flush()
    for index in range(160):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040d}",
            committed_at=datetime(2026, 1, 1).replace(day=1 + index % 28),
            is_defect_introducing=index % 2 == 0,
        )
        session.add(commit)
        session.flush()
        values = {
            column: float(index + position)
            for position, column in enumerate(FEATURE_TO_COLUMN.values())
        }
        values["f8_fix"] = bool(index % 2)
        session.add(
            FeatureVector(
                commit_id=commit.id,
                feature_set="kamei14",
                **values,
            )
        )
    session.commit()

    prep = _prepare(session, repository, _config())

    assert len(prep.feature_names) == 5
    assert prep.config["normalization"]["method"] == "z-score"
    assert len(prep.data_train) + len(prep.data_test) == 160
