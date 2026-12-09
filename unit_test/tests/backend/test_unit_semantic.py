# === AI 辅助说明 ===
# 本文件共 16 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：14 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_semantic_06.md
"""语义特征提取的单元测试：编码器接口可注入，不加载真实 CodeBERT。

覆盖策略：
- 等价类：有语义向量 / 无语义向量 / 空向量；
- 边界值：空提交列表、空 diff 文本；
- 异常：编码器返回数量与提交数不一致时报错（禁止静默丢弃）。

用假编码器（FakeEncoder）隔离 torch 与模型权重，单元测试无需 GPU/联网。
"""

from __future__ import annotations

import builtins
from contextlib import nullcontext

import pytest

from app.models.feature_vector import FeatureSet
from app.offline.semantic import (
    DEFAULT_EMBEDDING_DIM,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL_NAME,
    EncodedText,
    SemanticBatch,
    TransformersCodeEncoder,
    extract_semantic_vector,
    extract_semantic_vectors,
    feature_set_for,
)


class FakeEncoder:
    """按文本长度生成伪向量，并记录被编码的文本。"""

    model_name = "fake-encoder"
    embedding_dim = 4
    max_tokens = 8

    def __init__(self, *, truncated_at: int | None = None, extra: bool = False) -> None:
        self.encoded: list[list[str]] = []
        self._truncated_at = truncated_at
        self._extra = extra

    def encode(self, texts):
        self.encoded.append(list(texts))
        results = [
            EncodedText(
                vector=[float(len(text))] * self.embedding_dim,
                truncated=self._truncated_at is not None and len(text) >= self._truncated_at,
            )
            for text in texts
        ]
        if self._extra:
            results.append(EncodedText(vector=[0.0], truncated=False))
        return results


class FakeRepo:
    """只提供 diff_text，隔离真实仓库。"""

    def __init__(self, diffs: dict[str, str]) -> None:
        self._diffs = diffs

    def diff_text(self, commit_hash: str) -> str:
        return self._diffs[commit_hash]


# --------------------------------------------------------------------------- #
# feature_set_for：按是否具备语义向量确定特征集
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("vector", "expected"),
    [
        ([0.1, 0.2], FeatureSet.KAMEI14_SEMANTIC),  # 正常：有语义向量
        (None, FeatureSet.KAMEI14),  # 边界：没有语义向量
        ([], FeatureSet.KAMEI14),  # 边界：空向量按「没有」处理
    ],
)
# 来源：[AI生成-人工修改]
def test_feature_set_for_uses_vector_presence(vector, expected: FeatureSet) -> None:
    """等价类：有向量 / 无向量；边界：空列表是假值，归入仅专家特征。"""
    # Arrange：参数已就位
    # Act
    result = feature_set_for(vector)
    # Assert（已复核）
    assert result is expected


# --------------------------------------------------------------------------- #
# SemanticBatch：总数与截断统计
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_semantic_batch_total_counts_vectors() -> None:
    """正常：total 等于向量数量。"""
    # Arrange
    batch = SemanticBatch(
        vectors={
            "c1": EncodedText(vector=[0.1], truncated=False),
            "c2": EncodedText(vector=[0.2], truncated=True),
        },
        truncated_count=1,
    )

    # Act
    result = batch.total

    # Assert（已复核）
    assert result == 2


# --------------------------------------------------------------------------- #
# 单条提取
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_extract_semantic_vector_passes_diff_text_to_encoder() -> None:
    """正常：编码器收到的正是该提交的 diff 文本。"""
    # Arrange
    encoder = FakeEncoder()
    repo = FakeRepo({"c1": "diff --git a.py"})

    # Act
    result = extract_semantic_vector(encoder, repo, "c1")

    # Assert（已复核）
    assert encoder.encoded == [["diff --git a.py"]]
    assert result.vector == [float(len("diff --git a.py"))] * 4


# 来源：[AI生成-人工修改]
def test_extract_semantic_vectors_maps_hashes_and_counts_truncation() -> None:
    """正常：按提交哈希建立向量映射，并统计被截断的提交数。"""
    # Arrange
    encoder = FakeEncoder(truncated_at=6)
    repo = FakeRepo({"c1": "short", "c2": "a very long diff text"})

    # Act
    batch = extract_semantic_vectors(encoder, repo, ["c1", "c2"])

    # Assert（已复核）
    assert set(batch.vectors) == {"c1", "c2"}
    assert batch.truncated_count == 1
    assert batch.total == 2


# 来源：[手写]
def test_extract_semantic_vectors_with_empty_input() -> None:
    """没有提交时返回空批次，不报错。"""
    encoder = FakeEncoder()
    repo = FakeRepo({})

    batch = extract_semantic_vectors(encoder, repo, [])

    # Assert（已复核）
    assert batch.vectors == {}
    assert batch.truncated_count == 0
    assert encoder.encoded == [[]]


# 来源：[AI生成-人工修改]
def test_extract_semantic_vectors_rejects_count_mismatch() -> None:
    """异常：编码器返回数量与提交数不一致必须报错（zip strict）。"""
    # Arrange
    encoder = FakeEncoder(extra=True)
    repo = FakeRepo({"c1": "diff"})

    # Act / Assert（已复核）
    with pytest.raises(ValueError):
        extract_semantic_vectors(encoder, repo, ["c1"])


# --------------------------------------------------------------------------- #
# 默认参数：与设计文档一致
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_default_encoder_parameters_match_design() -> None:
    """边界：默认模型名、向量维度、最大 token 数是约定值，改动需同步文档。"""
    # Arrange / Act
    params = (DEFAULT_MODEL_NAME, DEFAULT_EMBEDDING_DIM, DEFAULT_MAX_TOKENS)

    # Assert（已复核）
    assert params == ("microsoft/codebert-base", 768, 256)


# --------------------------------------------------------------------------- #
# 真实编码器的构造与批处理：用假 torch / 假 tokenizer 覆盖，不加载权重
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_transformers_encoder_reports_missing_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    """异常：缺少 torch/transformers 时抛出可读的 RuntimeError，而不是 ImportError。"""
    # Arrange
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name in {"torch", "transformers"}:
            raise ImportError("not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    # Act / Assert（已复核）
    with pytest.raises(RuntimeError, match="未安装 transformers/torch"):
        TransformersCodeEncoder()


class _FakeTensor:
    """只支持 [: , 0, :] 索引与 tolist。"""

    def __init__(self, rows: list[list[float]]) -> None:
        self._rows = rows

    def __getitem__(self, item):  # noqa: ANN001 - 模拟张量索引
        return self

    def tolist(self) -> list[list[float]]:
        return self._rows


class _FakeOutput:
    def __init__(self, rows: list[list[float]]) -> None:
        self.last_hidden_state = _FakeTensor(rows)


class _FakeModel:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, **inputs):
        self.calls += 1
        batch = inputs["input_ids"]
        return _FakeOutput([[float(len(text))] * 2 for text in batch])


class _FakeTokenizer:
    def __init__(self, max_tokens: int) -> None:
        self.max_tokens = max_tokens

    def __call__(self, texts, truncation=None, max_length=None, padding=None, return_tensors=None):
        if return_tensors is not None:
            return {"input_ids": list(texts)}
        if isinstance(texts, str):
            return {"input_ids": list(range(min(len(texts), max_length or self.max_tokens)))}
        return {
            "input_ids": [
                list(range(min(len(text), max_length or self.max_tokens))) for text in texts
            ]
        }


def make_encoder(
    batch_size: int = 2, max_tokens: int = 5
) -> tuple[TransformersCodeEncoder, _FakeModel]:
    """绕过 __init__ 构造一个使用假模型的编码器。"""
    encoder = object.__new__(TransformersCodeEncoder)
    encoder.model_name = "fake"
    encoder.max_tokens = max_tokens
    encoder.batch_size = batch_size
    encoder.embedding_dim = 2
    encoder._torch = type("FakeTorch", (), {"inference_mode": staticmethod(nullcontext)})
    encoder._tokenizer = _FakeTokenizer(max_tokens)
    model = _FakeModel()
    encoder._model = model
    return encoder, model


# 来源：[AI生成-人工修改]
def test_transformers_encoder_batches_and_flags_truncation() -> None:
    """正常：按 batch_size 分批编码，超过 max_tokens 的文本被标记为截断。"""
    # Arrange
    encoder, model = make_encoder(batch_size=2, max_tokens=5)
    texts = ["abc", "abcdefgh", "xy"]

    # Act
    result = encoder.encode(texts)

    # Assert（已复核）
    assert len(result) == 3
    assert [item.truncated for item in result] == [False, True, False]
    assert model.calls == 2  # 两条一批，共两批
    assert result[0].vector == [3.0, 3.0]


# 来源：[AI生成-人工修改]
def test_semantic_batch_total_is_zero_for_empty_batch() -> None:
    """边界：没有向量时 total 为 0。"""
    # Act
    batch = SemanticBatch(vectors={}, truncated_count=0)

    # Assert（已复核）
    assert batch.total == 0


# 来源：[AI生成-人工修改]
def test_semantic_batch_total_counts_each_vector_once() -> None:
    """正常：三个向量时 total 为 3。"""
    # Arrange
    batch = SemanticBatch(
        vectors={
            "c1": EncodedText(vector=[0.1], truncated=False),
            "c2": EncodedText(vector=[0.2], truncated=False),
            "c3": EncodedText(vector=[0.3], truncated=True),
        },
        truncated_count=1,
    )

    # Act / Assert（已复核）
    assert batch.total == 3


# 来源：[AI生成-人工修改]
def test_extract_semantic_vector_encodes_single_text() -> None:
    """正常：只编码一次，编码内容就是该提交的 diff。"""
    # Arrange
    encoder = FakeEncoder()
    repo = FakeRepo({"c1": "diff --git a/x b/x"})

    # Act
    result = extract_semantic_vector(encoder, repo, "c1")  # type: ignore[arg-type]

    # Assert（已复核）
    assert encoder.encoded == [["diff --git a/x b/x"]]
    assert result.vector == [float(len("diff --git a/x b/x"))] * 4


# 来源：[手写]
def test_extract_semantic_vector_handles_empty_diff() -> None:
    """diff 是空字符串时给零向量，也不算截断。"""
    encoder = FakeEncoder(truncated_at=1)
    repo = FakeRepo({"c1": ""})

    result = extract_semantic_vector(encoder, repo, "c1")  # type: ignore[arg-type]

    # Assert（已复核）
    assert result.vector == [0.0, 0.0, 0.0, 0.0]
    assert result.truncated is False


# 来源：[AI生成-人工修改]
def test_transformers_encoder_handles_empty_input() -> None:
    """边界：空列表直接返回空结果，不调用底层模型。"""
    # Arrange
    encoder, model = make_encoder(batch_size=2, max_tokens=5)

    # Act
    result = encoder.encode([])

    # Assert（已复核）
    assert result == []
    assert model.calls == 0
