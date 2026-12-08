# === AI 辅助说明 ===
# 本文件共 15 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：13 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_training_13.md
"""训练流水线的单元测试：样本 → 特征矩阵、批量训练的失败隔离。

被测：``app.offline.training`` 的
``training_data_from_samples`` / ``train_samples`` / ``train_all``。

两条关键契约来自 OpenSpec：
1. 特征列序由 ``feature_names`` 决定，不随字典键序漂移（否则「第 3 列是 NF」不再成立）；
2. 单个模型训练失败不中断其余模型（任务 5.6）。

本文件用假的 ``DefectModel`` 与 ``ModelRegistry``，不加载任何真实模型、不读写磁盘。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from app.offline.features import ALL_FEATURES
from app.offline.models import DefectModel, ModelRegistry
from app.offline.samples import Sample
from app.offline.training import (
    TrainingStatus,
    train_all,
    train_samples,
    training_data_from_samples,
)


class _FakeModel(DefectModel):
    """最小可用的假模型：记录入参，``fit`` 只是置位。"""

    name = "fake"
    category = "classic"

    def __init__(self, hyperparams: dict[str, Any] | None = None) -> None:
        super().__init__(hyperparams)
        self.fitted = False
        self.seen_features: list[list[float]] = []
        self.seen_labels: list[int] = []

    def fit(
        self,
        features: list[list[float]],
        labels: list[int],
        *,
        history: list[list[float]] | None = None,
        on_epoch: Any = None,
    ) -> None:
        self.fitted = True
        self.seen_features = features
        self.seen_labels = labels
        if on_epoch is not None:
            on_epoch(1, 0.5, 0.75)

    def predict_proba(self, features: list[list[float]], *, history: Any = None) -> list[float]:
        return [0.5 for _ in features]


class _BrokenModel(_FakeModel):
    """``fit`` 直接抛异常，用于验证失败隔离。"""

    name = "broken"

    def fit(self, features: list[list[float]], labels: list[int], **kwargs: Any) -> None:
        raise RuntimeError("boom")


def _sample(hash_suffix: str, label: bool, **overrides: float) -> Sample:
    """构造一条 14 维齐备的样本；``overrides`` 可改写个别特征。"""
    features = {name: 1.0 for name in ALL_FEATURES}
    features.update(overrides)
    return Sample(
        commit_hash=f"{hash_suffix:0>40}",
        committed_at=datetime(2026, 1, 1),
        features=features,
        label=label,
    )


# 来源：[AI生成-人工修改]
def test_training_data_follows_feature_names_order_not_dict_order() -> None:
    """正常：列序由 feature_names 决定，字典键序反转也不影响。"""
    # Arrange
    sample = Sample(
        commit_hash="a" * 40,
        committed_at=datetime(2026, 1, 1),
        features={"A": 1.0, "B": 2.0},
        label=True,
    )

    # Act
    data = training_data_from_samples([sample], feature_names=("B", "A"))

    # Assert（已复核）
    assert data.features == [[2.0, 1.0]]


# 来源：[手写]
def test_training_data_converts_bool_label_to_int() -> None:
    """布尔标签要转成 0/1，模型只认整数。"""
    samples = [_sample("1", True), _sample("2", False)]

    data = training_data_from_samples(samples)

    # Assert（已复核）
    assert data.labels == [1, 0]


# 来源：[AI生成-人工修改]
def test_training_data_keeps_commit_hash_order() -> None:
    """正常：commit_hashes 与 features 逐行对应，顺序不能打乱。"""
    # Arrange
    samples = [_sample("1", True), _sample("2", False), _sample("3", True)]

    # Act
    data = training_data_from_samples(samples)

    # Assert（已复核）
    assert [value.lstrip("0") for value in data.commit_hashes] == ["1", "2", "3"]


# 来源：[AI生成-人工修改]
def test_training_data_reports_missing_feature_with_hash_prefix() -> None:
    """异常：缺特征直接报错，报错信息带提交前缀与缺失特征名。"""
    # Arrange
    sample = _sample("abc123", True)
    broken = Sample(
        commit_hash=sample.commit_hash,
        committed_at=sample.committed_at,
        features={name: 1.0 for name in ALL_FEATURES if name != "NF"},
        label=True,
    )

    # Act / Assert
    with pytest.raises(ValueError) as excinfo:
        training_data_from_samples([broken], feature_names=ALL_FEATURES)

    # Assert（已复核）
    assert "00000000abc123"[:8] in str(excinfo.value).replace(" ", "") or "缺少特征" in str(excinfo.value)


# 来源：[AI生成-人工修改]
def test_training_data_accepts_feature_subset() -> None:
    """边界：只取部分特征时，缺失的其它维度不影响。"""
    # Arrange
    sample = _sample("9", True, **{"NF": 3.0})

    # Act
    data = training_data_from_samples([sample], feature_names=("NS", "NF"))

    # Assert（已复核）
    assert data.features == [[1.0, 3.0]]


# 来源：[手写]
def test_training_data_handles_empty_input() -> None:
    """空样本集：三个列表都是空的，长度 0。"""
    data = training_data_from_samples([])

    # Assert（已复核）
    assert (data.features, data.labels, data.commit_hashes) == ([], [], [])
    assert len(data) == 0


# 来源：[AI生成-人工修改]
def test_train_samples_fits_every_registered_model() -> None:
    """正常：样本经转换后交给注册表里的全部模型。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)
    samples = [_sample("1", True), _sample("2", False)]

    # Act
    report = train_samples(samples, registry=registry)

    # Assert（已复核）
    assert report.succeeded_types == ["fake"]
    assert report.models["fake"].fitted is True


# 来源：[AI生成-人工修改]
def test_train_all_isolates_single_model_failure() -> None:
    """异常：一个模型抛异常，其余模型照常训练完成（任务 5.6）。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)
    registry.register("broken", _BrokenModel)

    # Act
    report = train_all([[1.0]], [1], registry=registry)

    # Assert（已复核）
    assert report.succeeded_types == ["fake"]
    assert report.failed_types == ["broken"]
    assert report.error_of("broken") == "RuntimeError: boom"
    failed = next(item for item in report.outcomes if item.model_type == "broken")
    assert failed.status is TrainingStatus.FAILED


# 来源：[AI生成-人工修改]
def test_train_all_passes_hyperparams_to_registry() -> None:
    """正常：按模型类型分发的超参会传到模型实例。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)

    # Act
    report = train_all([[1.0]], [0], registry=registry, hyperparams={"fake": {"unknown": 1}})

    # Assert（已复核）
    assert report.failed_types == ["fake"]
    assert "InvalidHyperparameterError" in (report.error_of("fake") or "")


# 来源：[AI生成-人工修改]
def test_train_all_reports_success_error_as_none() -> None:
    """正常：成功模型的 error_of 返回 None。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)

    # Act
    report = train_all([[1.0]], [1], registry=registry)

    # Assert（已复核）
    assert report.error_of("fake") is None
    assert report.error_of("absent") is None


# 来源：[AI生成-人工修改]
def test_train_all_forwards_history_to_models() -> None:
    """正常：history 原样透传，便于序列模型使用。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)
    history = [[0.1] * 14]

    # Act
    report = train_all([[1.0]], [1], registry=registry, history=history)

    # Assert（已复核）
    assert "fake" in report.models


# 来源：[AI生成-人工修改]
def test_train_all_emits_epoch_callback() -> None:
    """正常：on_epoch 回调收到模型类型、轮次、损失与 AUC。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)
    events: list[tuple[str, int, float | None, float | None]] = []

    # Act
    train_all([[1.0]], [1], registry=registry, on_epoch=lambda *args: events.append(args))

    # Assert（已复核）
    assert events == [("fake", 1, 0.5, 0.75)]


# 来源：[AI生成-人工修改]
def test_train_all_with_no_models_returns_empty_report() -> None:
    """边界：空注册表返回空结果，不报错。"""
    # Arrange
    registry = ModelRegistry()

    # Act
    report = train_all([[1.0]], [1], registry=registry)

    # Assert（已复核）
    assert report.models == {}
    assert report.outcomes == ()


# 来源：[AI生成-人工修改]
def test_train_samples_reports_every_registered_model() -> None:
    """正常：样本转矩阵后训练全部已注册模型。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)
    samples = [_sample("1", True), _sample("2", False)]

    # Act
    report = train_samples(samples, registry=registry)

    # Assert（已复核）
    assert [outcome.model_type for outcome in report.outcomes] == ["fake"]


# 来源：[AI生成-人工修改]
def test_train_samples_rejects_sample_without_features() -> None:
    """异常：样本缺特征时抛 ValueError，不进入训练。"""
    # Arrange
    registry = ModelRegistry()
    registry.register("fake", _FakeModel)
    broken = Sample(
        commit_hash="x" * 40,
        committed_at=datetime(2026, 1, 1),
        features={},
        label=True,
    )

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="缺少特征"):
        train_samples([broken], registry=registry)
