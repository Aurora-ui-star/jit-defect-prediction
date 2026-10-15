"""代码深层语义特征提取（4.7 / 4.8 / 4.9）。

口径见本变更 design.md 的 D3 / D10 / D21 / D22：
编码器可注入（默认 CodeBERT，CLS 池化），截断由编码器负责并回报，
特征集标识按「是否具备语义向量」显式确定。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.models.feature_vector import FeatureSet
from app.offline.repo import GitRepo

DEFAULT_MODEL_NAME = "microsoft/codebert-base"
DEFAULT_EMBEDDING_DIM = 768
DEFAULT_MAX_TOKENS = 512


@dataclass(frozen=True)
class EncodedText:
    """一次编码的结果：向量 + 是否发生截断。"""

    vector: list[float]
    truncated: bool


class CodeEncoder(Protocol):
    """代码文本 → 向量 的编码器接口（D21：可注入，便于换模型与测试）。"""

    model_name: str
    embedding_dim: int
    max_tokens: int

    def encode(self, texts: Sequence[str]) -> list[EncodedText]: ...


@dataclass(frozen=True)
class SemanticBatch:
    """一批提交的语义向量与截断统计。"""

    vectors: dict[str, EncodedText]
    truncated_count: int

    @property
    def total(self) -> int:
        """本批提交数。"""
        return len(self.vectors)


def extract_semantic_vector(
    encoder: CodeEncoder,
    repo: GitRepo,
    commit_hash: str,
) -> EncodedText:
    """提取一次提交的语义特征向量（4.7）。"""
    return encoder.encode([repo.diff_text(commit_hash)])[0]


def extract_semantic_vectors(
    encoder: CodeEncoder,
    repo: GitRepo,
    commit_hashes: Sequence[str],
) -> SemanticBatch:
    """批量提取语义特征向量，并统计被截断的提交数（4.7 / 4.8）。"""
    encoded = encoder.encode([repo.diff_text(item) for item in commit_hashes])
    vectors = dict(zip(commit_hashes, encoded, strict=True))
    return SemanticBatch(
        vectors=vectors,
        truncated_count=sum(1 for item in encoded if item.truncated),
    )


def feature_set_for(semantic_vector: Sequence[float] | None) -> FeatureSet:
    """按是否具备语义向量确定特征集标识（4.9 / D3 / D22）。"""
    return FeatureSet.KAMEI14_SEMANTIC if semantic_vector else FeatureSet.KAMEI14


class TransformersCodeEncoder:
    """基于 transformers 的真实编码器：默认 CodeBERT，取 CLS 池化向量。

    `transformers` 与 `torch` 按需导入——未安装或未下载权重时，只影响本类
    的构造，不影响离线层其余功能与单元测试（见 D21）。
    """

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL_NAME,
        *,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> None:
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:  # pragma: no cover - 依赖缺失时的明确提示
            raise RuntimeError(
                "未安装 transformers/torch，无法构造真实编码器；离线层其余功能不受影响"
            ) from exc

        self.model_name = model_name
        self.max_tokens = max_tokens
        self._torch = torch
        self._tokenizer = AutoTokenizer.from_pretrained(model_name)
        self._model = AutoModel.from_pretrained(model_name)
        self._model.eval()
        self.embedding_dim = int(self._model.config.hidden_size)

    def encode(self, texts: Sequence[str]) -> list[EncodedText]:
        """逐条编码；超出最大长度时截断并标记（D22）。"""
        results: list[EncodedText] = []
        for text in texts:
            token_count = len(self._tokenizer(text)["input_ids"])
            inputs = self._tokenizer(
                text,
                truncation=True,
                max_length=self.max_tokens,
                return_tensors="pt",
            )
            with self._torch.no_grad():
                outputs = self._model(**inputs)
            vector = outputs.last_hidden_state[:, 0, :].squeeze(0).tolist()
            results.append(EncodedText(vector=vector, truncated=token_count > self.max_tokens))
        return results
