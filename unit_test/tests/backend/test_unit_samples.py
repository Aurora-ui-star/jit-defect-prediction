# === AI 辅助说明 ===
# 本文件共 9 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：7 条（人工逐条复核：输入/期望与 samples 实现一致）
# [手写]：2 条（空输入、样本不足两条最简用例由人工改写）
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_samples_04.md
"""样本组装与时间切分的纯函数单元测试。

覆盖策略：
- 等价类：特征齐全且有标签 / 缺特征 / 缺标签；
- 边界值：样本数正好等于下限、比例极小（训练集至少 1 条）、比例 1.0（测试集至少 1 条）；
- 异常：样本不足时抛 ``InsufficientSamplesError``。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.offline.samples import (
    MIN_SAMPLES,
    TRAIN_RATIO,
    CommitRecord,
    InsufficientSamplesError,
    Sample,
    assemble_samples,
    split_by_time,
)

BASE = datetime(2026, 3, 1, 12, 0, 0)


_DEFAULT = object()


def make_record(
    index: int,
    *,
    features: dict[str, float] | None | object = _DEFAULT,
    label: bool | None = True,
) -> CommitRecord:
    """构造一条候选样本：时间随 index 递增；features 显式传 None 表示缺特征。"""
    return CommitRecord(
        commit_hash=f"c{index:03d}",
        committed_at=BASE + timedelta(days=index),
        features={"NS": 1.0} if features is _DEFAULT else features,  # type: ignore[arg-type]
        is_defect_introducing=label,
    )


def make_samples(count: int) -> list[Sample]:
    """构造 count 条合法样本，时间递增。"""
    return [
        Sample(
            commit_hash=f"c{index:03d}",
            committed_at=BASE + timedelta(days=index),
            features={"NS": 1.0},
            label=index % 2 == 0,
        )
        for index in range(count)
    ]


# --------------------------------------------------------------------------- #
# assemble_samples：过滤缺特征 / 缺标签，并按时间排序
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_assemble_samples_keeps_only_complete_records() -> None:
    """等价类：特征齐全 + 有标签才保留，缺任一项都被排除。"""
    # Arrange
    records = [
        make_record(1),  # 正常：齐全
        make_record(2, features=None),  # 缺特征
        make_record(3, label=None),  # 缺标签
        make_record(4, label=False),  # 正常：负例也要保留
    ]

    # Act
    result = assemble_samples(records)

    # Assert（已复核）
    assert [sample.commit_hash for sample in result] == ["c001", "c004"]
    assert [sample.label for sample in result] == [True, False]


# 来源：[AI生成-人工修改]
def test_assemble_samples_sorts_by_commit_time() -> None:
    """边界：输入乱序时输出按提交时间升序。"""
    # Arrange
    records = [make_record(5), make_record(1), make_record(3)]

    # Act
    result = assemble_samples(records)

    # Assert（已复核）
    assert [sample.commit_hash for sample in result] == ["c001", "c003", "c005"]


# 来源：[手写]
def test_assemble_samples_with_empty_input_returns_empty_list() -> None:
    """空输入：没有提交记录时返回空列表。"""
    records: list[CommitRecord] = []

    result = assemble_samples(records)

    # Assert（已复核）
    assert result == []


# --------------------------------------------------------------------------- #
# split_by_time：按时间切分与最小样本约束
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_split_by_time_uses_default_ratio() -> None:
    """正常：默认 80/20 切分，训练集在前、测试集在后，且不重叠。"""
    # Arrange
    samples = make_samples(10)

    # Act
    train, test = split_by_time(samples)

    # Assert（已复核）
    assert len(train) == 8
    assert len(test) == 2
    assert TRAIN_RATIO == 0.8
    assert train[-1].committed_at < test[0].committed_at


# 来源：[AI生成-人工修改]
def test_split_by_time_accepts_exactly_min_samples() -> None:
    """边界：样本数恰好等于下限时应正常切分，而不是报错。"""
    # Arrange
    samples = make_samples(MIN_SAMPLES)

    # Act
    train, test = split_by_time(samples)

    # Assert（已复核）
    assert len(train) + len(test) == MIN_SAMPLES
    assert len(train) >= 1
    assert len(test) >= 1


# 来源：[手写]
def test_split_by_time_rejects_too_few_samples() -> None:
    """样本太少（比下限少 1 条）时抛 InsufficientSamplesError。"""
    samples = make_samples(MIN_SAMPLES - 1)

    # Act / Assert（已复核）
    with pytest.raises(InsufficientSamplesError, match="低于训练所需的最小规模"):
        split_by_time(samples)


# 来源：[AI生成-人工修改]
def test_split_by_time_keeps_at_least_one_training_sample() -> None:
    """边界：比例极小时训练集仍至少 1 条，避免切出空训练集。"""
    # Arrange
    samples = make_samples(10)

    # Act
    train, test = split_by_time(samples, train_ratio=0.01)

    # Assert（已复核）
    assert len(train) == 1
    assert len(test) == 9


# 来源：[AI生成-人工修改]
def test_split_by_time_keeps_at_least_one_test_sample() -> None:
    """边界：比例 1.0 时测试集仍至少 1 条，避免切出空测试集。"""
    # Arrange
    samples = make_samples(10)

    # Act
    train, test = split_by_time(samples, train_ratio=1.0)

    # Assert（已复核）
    assert len(train) == 9
    assert len(test) == 1


# 来源：[AI生成-人工修改]
def test_split_by_time_respects_min_samples_argument() -> None:
    """边界：自定义下限生效（3 条样本按 min_samples=3 可以切分）。"""
    # Arrange
    samples = make_samples(3)

    # Act
    train, test = split_by_time(samples, train_ratio=0.6, min_samples=3)

    # Assert（已复核）
    assert (len(train), len(test)) == (1, 2)
