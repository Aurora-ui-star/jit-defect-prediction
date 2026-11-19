# === AI 辅助说明 ===
# 本文件共 15 条测试用例
# [AI生成]：2 条
# [AI生成-人工修改]：11 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_cleaning_08.md
"""数据清洗纯逻辑的单元测试：特征键、缺失判定、分桶边界、标签冲突识别。

覆盖策略：
- 等价类：特征完全相同 / 不完全相同 / 标注一致 / 标注相反 / 标注缺失；
- 边界值：全空向量、常数序列、空值序列、桶数大于样本数；
- 隔离：用假仓库替换 ``FeatureVectorRepo``，不连接数据库。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.models.feature_vector import FEATURE_NAMES
from app.services import cleaning
from app.services.cleaning import (
    CLEANING_STEPS,
    _bin_edges,
    _feature_key,
    _has_missing,
    label_conflicts,
)

FIRST = FEATURE_NAMES[0]
LAST = FEATURE_NAMES[-1]


def make_vector(
    values: dict[str, float | None] | None = None, *, fill: float | None = 1.0
) -> SimpleNamespace:
    """构造一个特征向量：未指定的维度用 fill 填充。"""
    merged = dict.fromkeys(FEATURE_NAMES, fill)
    if values:
        merged.update(values)
    return SimpleNamespace(**merged)


def make_commit(label: bool | None) -> SimpleNamespace:
    """构造只带标签的提交。"""
    return SimpleNamespace(is_defect_introducing=label)


class FakeVectorRepo:
    """替换 FeatureVectorRepo：返回预置的 (特征向量, 提交) 列表。"""

    def __init__(self, rows):
        self._rows = rows

    def list_by_repository(self, *args, **kwargs):  # noqa: ANN002, ANN003 - 与真实仓储同签名
        return list(self._rows)


def install_repo(monkeypatch: pytest.MonkeyPatch, rows) -> None:
    """把 label_conflicts 内部的仓储替换成假实现。"""
    monkeypatch.setattr(cleaning, "FeatureVectorRepo", lambda session: FakeVectorRepo(rows))


# --------------------------------------------------------------------------- #
# 清洗步骤常量
# --------------------------------------------------------------------------- #
# 来源：[手写]
def test_cleaning_steps_are_the_three_documented_ones() -> None:
    """清洗步骤就是这三项，顺序固定。"""
    steps = CLEANING_STEPS

    # Assert（已复核）
    assert steps == ("dedupe", "drop_missing", "resolve_inconsistent")


# --------------------------------------------------------------------------- #
# 特征键与缺失判定
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_feature_key_preserves_feature_order() -> None:
    """正常：特征键按 FEATURE_NAMES 顺序排列，相同取值得到相同键。"""
    # Arrange
    vector = make_vector({FIRST: 3.0, LAST: 7.0})

    # Act
    key = _feature_key(vector)

    # Assert（已复核）
    assert key == tuple(getattr(vector, name) for name in FEATURE_NAMES)
    assert key[0] == 3.0
    assert key[-1] == 7.0


# 来源：[AI生成]（按原文保留，未改动）
# 该用例由 AI 生成，人工复核后原样保留
def test_feature_key_is_hashable_and_comparable() -> None:
    """正常：特征键可用于分组（可哈希、可比较）。"""
    # Arrange
    first = _feature_key(make_vector({FIRST: 2.0}))
    second = _feature_key(make_vector({FIRST: 2.0}))

    # Act
    grouped = {first: 1}
    grouped[second] = grouped.get(second, 0) + 1

    # Assert（已复核）
    assert len(grouped) == 1
    assert grouped[first] == 2


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({}, False),  # 边界：没有缺失
        ({FIRST: None}, True),  # 正常：任一维缺失即算缺失
        ({LAST: None}, True),  # 正常：末维缺失同样算
    ],
)
# 来源：[AI生成-人工修改]
def test_has_missing_detects_any_null_dimension(
    values: dict[str, float | None], expected: bool
) -> None:
    """等价类：完整 / 残缺；边界：首维与末维缺失。"""
    # Arrange
    vector = make_vector(values)
    # Act
    result = _has_missing(vector)
    # Assert（已复核）
    assert result is expected


# --------------------------------------------------------------------------- #
# 分桶边界：严格递增且覆盖最大值
# --------------------------------------------------------------------------- #
# 来源：[手写]
def test_bin_edges_with_empty_values_returns_default_range() -> None:
    """没有取值时直接返回 [0, 1]，不会除零。"""
    values: list[float] = []

    edges = _bin_edges(values, bins=4)

    # Assert（已复核）
    assert edges == [0.0, 1.0]


# 来源：[AI生成-人工修改]
def test_bin_edges_are_strictly_increasing() -> None:
    """正常：等频分位点生成的边界必须严格递增（分桶下标依赖该性质）。"""
    # Arrange
    values = [float(value) for value in range(20)]

    # Act
    edges = _bin_edges(values, bins=4)

    # Assert（已复核）
    assert all(left < right for left, right in zip(edges, edges[1:], strict=False))
    assert edges[0] == 0.0
    assert edges[-1] == 19.0


# 来源：[AI生成-人工修改]
def test_bin_edges_constant_values_do_not_collapse() -> None:
    """边界：所有取值相同时，最后一个边界要被抬高，保证区间非空。"""
    # Arrange
    values = [5.0, 5.0, 5.0]

    # Act
    edges = _bin_edges(values, bins=3)

    # Assert（已复核）
    assert edges[0] == 5.0
    assert edges[-1] > 5.0
    assert all(left < right for left, right in zip(edges, edges[1:], strict=False))


# --------------------------------------------------------------------------- #
# label_conflicts：特征相同、标注相反
# --------------------------------------------------------------------------- #
# 来源：[AI生成]（按原文保留，未改动）
# 该用例由 AI 生成，人工复核后原样保留
def test_label_conflicts_detects_same_features_with_opposite_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """正常：14 维特征完全相同但标注一正一负，该组被判为冲突。"""
    # Arrange
    vector_a = make_vector()
    vector_b = make_vector()
    rows = [(vector_a, make_commit(True)), (vector_b, make_commit(False))]
    install_repo(monkeypatch, rows)
    repository = SimpleNamespace(id=1)

    # Act
    result = label_conflicts(session=None, repository=repository)  # type: ignore[arg-type]

    # Assert（已复核）
    assert len(result) == 1
    assert list(result.values()) == [[False, True]]


# 来源：[AI生成-人工修改]
def test_label_conflicts_ignores_consistent_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    """边界：特征相同、标注一致时不算冲突。"""
    # Arrange
    rows = [(make_vector(), make_commit(True)), (make_vector(), make_commit(True))]
    install_repo(monkeypatch, rows)

    # Act
    result = label_conflicts(session=None, repository=SimpleNamespace(id=1))  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_label_conflicts_skips_unlabeled_samples(monkeypatch: pytest.MonkeyPatch) -> None:
    """边界：未标注样本不参与冲突判定（它不构成矛盾）。"""
    # Arrange
    rows = [(make_vector(), make_commit(None)), (make_vector(), make_commit(True))]
    install_repo(monkeypatch, rows)

    # Act
    result = label_conflicts(session=None, repository=SimpleNamespace(id=1))  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_label_conflicts_skips_all_null_vectors(monkeypatch: pytest.MonkeyPatch) -> None:
    """边界：全空向量没有可比特征，不参与「特征相同」判定。"""
    # Arrange
    rows = [
        (make_vector(fill=None), make_commit(True)),
        (make_vector(fill=None), make_commit(False)),
    ]
    install_repo(monkeypatch, rows)

    # Act
    result = label_conflicts(session=None, repository=SimpleNamespace(id=1))  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_label_conflicts_distinguishes_different_features(monkeypatch: pytest.MonkeyPatch) -> None:
    """边界：特征不同即使标注相反也不算冲突。"""
    # Arrange
    rows = [
        (make_vector({FIRST: 1.0}), make_commit(True)),
        (make_vector({FIRST: 2.0}), make_commit(False)),
    ]
    install_repo(monkeypatch, rows)

    # Act
    result = label_conflicts(session=None, repository=SimpleNamespace(id=1))  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_feature_key_distinguishes_single_dimension_change() -> None:
    """边界：只改一个维度也会得到不同的键。"""
    # Arrange
    left = make_vector({FIRST: 1.0})
    right = make_vector({FIRST: 2.0})

    # Act / Assert（已复核）
    assert _feature_key(left) != _feature_key(right)
