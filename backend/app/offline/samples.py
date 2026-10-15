"""样本组装与按时间顺序切分（4.4 / 4.5 / 4.6）。

口径见本变更 design.md 的 D20；切分沿用 add-kamei-features 的 D5。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

MIN_SAMPLES = 10
TRAIN_RATIO = 0.8


class InsufficientSamplesError(RuntimeError):
    """可用样本低于训练所需的最小规模。"""


@dataclass(frozen=True)
class CommitRecord:
    """一条候选样本：提交元数据 + 特征 + 标签。"""

    commit_hash: str
    committed_at: datetime
    features: Mapping[str, float] | None
    is_defect_introducing: bool | None


@dataclass(frozen=True)
class Sample:
    """一条建模样本。"""

    commit_hash: str
    committed_at: datetime
    features: Mapping[str, float]
    label: bool


def assemble_samples(records: Sequence[CommitRecord]) -> list[Sample]:
    """组装样本集：特征缺失或标签未确定的提交被排除（4.4）。"""
    samples = [
        Sample(
            commit_hash=record.commit_hash,
            committed_at=record.committed_at,
            features=record.features,  # type: ignore[arg-type]
            label=record.is_defect_introducing,  # type: ignore[arg-type]
        )
        for record in records
        if record.features is not None and record.is_defect_introducing is not None
    ]
    return sorted(samples, key=lambda sample: sample.committed_at)


def split_by_time(
    samples: Sequence[Sample],
    *,
    train_ratio: float = TRAIN_RATIO,
    min_samples: int = MIN_SAMPLES,
) -> tuple[list[Sample], list[Sample]]:
    """按提交时间顺序切分训练集与测试集（4.5）；样本不足则终止（4.6）。"""
    ordered = sorted(samples, key=lambda sample: sample.committed_at)
    if len(ordered) < min_samples:
        raise InsufficientSamplesError(
            f"可用样本 {len(ordered)} 条，低于训练所需的最小规模 {min_samples} 条"
        )
    cut = max(1, min(len(ordered) - 1, int(len(ordered) * train_ratio)))
    return ordered[:cut], ordered[cut:]
