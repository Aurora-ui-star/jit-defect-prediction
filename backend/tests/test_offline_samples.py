"""样本组装与切分测试（任务 4.4 / 4.5 / 4.6）。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.offline import CommitRecord, InsufficientSamplesError, assemble_samples, split_by_time

BASE = datetime(2026, 1, 1, 10, 0, 0)


def _record(index: int, *, label: bool | None, features: bool = True) -> CommitRecord:
    return CommitRecord(
        commit_hash=f"{index:040d}",
        committed_at=BASE + timedelta(days=index),
        features={"NS": 1.0} if features else None,
        is_defect_introducing=label,
    )


def test_assemble_samples_excludes_undetermined_labels() -> None:
    records = [
        _record(1, label=True),
        _record(2, label=None),  # 标签未确定 → 排除
        _record(3, label=False),
        _record(4, label=True, features=False),  # 特征缺失 → 排除
    ]

    samples = assemble_samples(records)

    assert [sample.commit_hash for sample in samples] == [f"{1:040d}", f"{3:040d}"]
    assert [sample.label for sample in samples] == [True, False]


def test_assemble_samples_sorts_by_commit_time() -> None:
    records = [_record(3, label=True), _record(1, label=False), _record(2, label=True)]

    samples = assemble_samples(records)

    times = [sample.committed_at for sample in samples]
    assert times == sorted(times)


def test_split_by_time_keeps_temporal_order() -> None:
    samples = assemble_samples([_record(index, label=index % 2 == 0) for index in range(10)])

    train, test = split_by_time(samples, train_ratio=0.8)

    assert len(train) == 8
    assert len(test) == 2
    assert max(sample.committed_at for sample in train) < min(
        sample.committed_at for sample in test
    )


def test_split_by_time_rejects_insufficient_samples() -> None:
    samples = assemble_samples([_record(index, label=True) for index in range(3)])

    with pytest.raises(InsufficientSamplesError) as error:
        split_by_time(samples, min_samples=10)

    assert "3" in str(error.value)
    assert "10" in str(error.value)


def test_split_by_time_accepts_exactly_min_samples() -> None:
    samples = assemble_samples([_record(index, label=True) for index in range(10)])

    train, test = split_by_time(samples, min_samples=10)

    assert len(train) + len(test) == 10
    assert train and test
