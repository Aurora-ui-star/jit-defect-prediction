"""代码语义特征测试（任务 4.7 / 4.8 / 4.9）。

用确定性的假编码器验证管线；真实 CodeBERT 的验证见文件末尾的可选用例。
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models import Commit, FeatureSet
from app.offline import (
    EncodedText,
    GitRepo,
    TransformersCodeEncoder,
    extract_semantic_vector,
    extract_semantic_vectors,
    feature_set_for,
    save_features,
)
from app.repositories import CommitRepo, FeatureVectorRepo, RepositoryRepo

FAKE_DIM = 8
URL = "https://github.com/apache/activemq"
COMMITTED_AT = datetime(2026, 9, 18, 10, 24)
T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-02T10:00:00+00:00"

FEATURES: dict[str, float] = {
    "NS": 1.0,
    "ND": 1.0,
    "NF": 1.0,
    "Entropy": 0.0,
    "LA": 2.0,
    "LD": 1.0,
    "LT": 3.0,
    "FIX": 0.0,
    "NDEV": 1.0,
    "AGE": 0.0,
    "SEXP": 1.0,
    "REXP": 1.0,
    "EXP": 2.0,
    "NUC": 1.0,
}


class FakeEncoder:
    """确定性假编码器：按截断后的字符数产出定长向量。"""

    model_name = "fake-encoder"

    def __init__(self, *, embedding_dim: int = FAKE_DIM, max_tokens: int = 10_000) -> None:
        self.embedding_dim = embedding_dim
        self.max_tokens = max_tokens

    def encode(self, texts: Sequence[str]) -> list[EncodedText]:
        results: list[EncodedText] = []
        for text in texts:
            truncated = len(text) > self.max_tokens
            body = text[: self.max_tokens] if truncated else text
            results.append(
                EncodedText(
                    vector=[float(len(body) % 7)] * self.embedding_dim,
                    truncated=truncated,
                )
            )
        return results


def _git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _commit(path: Path, message: str, when: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": "Alice",
        "GIT_AUTHOR_EMAIL": "alice@example.com",
        "GIT_COMMITTER_NAME": "Alice",
        "GIT_COMMITTER_EMAIL": "alice@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def semantic_repo(tmp_path: Path) -> Path:
    path = tmp_path / "semantic"
    path.mkdir()
    _git(path, "init", "-q")

    (path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "feat: 初始实现", T1)

    (path / "a.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "feat: 调整实现", T2)
    return path


def _make_commit(session: Session) -> Commit:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    commit = CommitRepo(session).upsert(
        Commit(repository_id=repository.id, commit_hash="a" * 40, committed_at=COMMITTED_AT)
    )
    session.commit()
    return commit


def test_diff_text_returns_patch(semantic_repo: Path) -> None:
    repo = GitRepo(semantic_repo)

    patch = repo.diff_text(_git(semantic_repo, "rev-parse", "HEAD"))

    assert patch.startswith("diff --git")
    assert "return 2" in patch


def test_extract_semantic_vector_has_fixed_dimension(semantic_repo: Path) -> None:
    repo = GitRepo(semantic_repo)

    result = extract_semantic_vector(FakeEncoder(), repo, _git(semantic_repo, "rev-parse", "HEAD"))

    assert len(result.vector) == FAKE_DIM
    assert result.truncated is False


def test_extract_semantic_vectors_covers_all_commits(semantic_repo: Path) -> None:
    repo = GitRepo(semantic_repo)
    hashes = [commit.hash for commit in repo.timeline()]

    batch = extract_semantic_vectors(FakeEncoder(), repo, hashes)

    assert set(batch.vectors) == set(hashes)
    assert batch.total == 2
    assert batch.truncated_count == 0
    assert all(len(item.vector) == FAKE_DIM for item in batch.vectors.values())


def test_truncation_is_reported_not_raised(semantic_repo: Path) -> None:
    repo = GitRepo(semantic_repo)
    hashes = [commit.hash for commit in repo.timeline()]

    batch = extract_semantic_vectors(FakeEncoder(max_tokens=5), repo, hashes)

    assert batch.truncated_count == 2  # 两条补丁都超长
    assert all(item.truncated for item in batch.vectors.values())
    assert all(len(item.vector) == FAKE_DIM for item in batch.vectors.values())


@pytest.mark.parametrize(
    ("vector", "expected"),
    [
        (None, FeatureSet.KAMEI14),
        ([], FeatureSet.KAMEI14),
        ([0.1, 0.2], FeatureSet.KAMEI14_SEMANTIC),
    ],
)
def test_feature_set_for(vector: list[float] | None, expected: FeatureSet) -> None:
    assert feature_set_for(vector) is expected


def test_save_features_sets_kamei14_without_semantic_vector(session: Session) -> None:
    commit = _make_commit(session)

    saved = save_features(session, commit.id, FEATURES)

    assert saved.feature_set == FeatureSet.KAMEI14.value
    assert saved.semantic_vector is None


def test_save_features_sets_kamei14_semantic_with_vector(session: Session) -> None:
    commit = _make_commit(session)
    vector = [0.5] * FAKE_DIM

    saved = save_features(session, commit.id, FEATURES, semantic_vector=vector)

    assert saved.feature_set == FeatureSet.KAMEI14_SEMANTIC.value
    assert saved.semantic_vector == vector
    assert FeatureVectorRepo(session).count() == 1


def test_resaving_with_semantic_vector_switches_feature_set(session: Session) -> None:
    commit = _make_commit(session)
    vectors = FeatureVectorRepo(session)

    first = save_features(session, commit.id, FEATURES)
    second = save_features(session, commit.id, FEATURES, semantic_vector=[0.25] * FAKE_DIM)

    assert vectors.count() == 1  # 幂等：不产生重复行
    assert second.id == first.id
    assert second.feature_set == FeatureSet.KAMEI14_SEMANTIC.value
    assert second.semantic_vector == [0.25] * FAKE_DIM


@pytest.mark.skipif(
    os.environ.get("JIT_RUN_MODEL_TESTS") != "1",
    reason="需先下载 CodeBERT 权重并设置 JIT_RUN_MODEL_TESTS=1",
)
def test_real_codebert_encoder_produces_768_dimension_vector() -> None:
    """真实模型验证（取得运行证据用），默认跳过。"""
    encoder = TransformersCodeEncoder()

    assert encoder.model_name == "microsoft/codebert-base"
    assert encoder.embedding_dim == 768

    result = encoder.encode(["def f(x):\n    return x + 1\n"])[0]
    assert len(result.vector) == 768
    assert result.truncated is False
