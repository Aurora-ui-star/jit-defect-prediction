"""特征幂等落库测试（任务 4.3）。

验证方式：同一提交重复计算后 feature_vector 行数不变。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Commit, FeatureVector
from app.offline import feature_vector_kwargs, save_features
from app.repositories import CommitRepo, FeatureVectorRepo, RepositoryRepo

URL = "https://github.com/apache/activemq"
COMMITTED_AT = datetime(2026, 9, 18, 10, 24)

FEATURES: dict[str, float] = {
    "NS": 2.0,
    "ND": 2.0,
    "NF": 3.0,
    "Entropy": 1.0,
    "LA": 4.0,
    "LD": 1.0,
    "LT": 12.0,
    "FIX": 1.0,
    "NDEV": 2.0,
    "AGE": 40.0,
    "SEXP": 3.0,
    "REXP": 2.0,
    "EXP": 5.0,
    "NUC": 4.0,
}


def _make_commit(session: Session) -> Commit:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    commit = CommitRepo(session).upsert(
        Commit(repository_id=repository.id, commit_hash="a" * 40, committed_at=COMMITTED_AT)
    )
    session.commit()
    return commit


def test_feature_vector_kwargs_maps_all_fourteen_columns() -> None:
    kwargs = feature_vector_kwargs(FEATURES)

    assert len(kwargs) == 14
    assert kwargs["f1_ns"] == 2
    assert isinstance(kwargs["f1_ns"], int)
    assert kwargs["f4_entropy"] == 1.0
    assert isinstance(kwargs["f4_entropy"], float)
    assert kwargs["f8_fix"] is True  # Boolean 列收敛为 bool
    assert kwargs["f14_nuc"] == 4
    assert "FIX" not in kwargs


def test_feature_vector_kwargs_ignores_missing_features() -> None:
    assert feature_vector_kwargs({"NS": 1.0}) == {"f1_ns": 1}


def test_save_features_is_idempotent(session: Session) -> None:
    commit = _make_commit(session)
    vectors = FeatureVectorRepo(session)

    first = save_features(session, commit.id, FEATURES)
    second = save_features(session, commit.id, {**FEATURES, "NF": 5.0, "EXP": 9.0})

    assert vectors.count() == 1
    assert second.id == first.id
    assert second.f3_nf == 5
    assert second.f13_exp == 9
    assert vectors.get_by_commit(commit.id) is first


def test_saved_feature_vector_round_trips(session: Session) -> None:
    commit = _make_commit(session)

    saved = save_features(session, commit.id, FEATURES)

    assert isinstance(saved, FeatureVector)
    assert saved.f8_fix is True
    assert saved.f14_nuc == 4
    assert saved.feature_set == "kamei14"
    assert len(saved.to_array()) == 14
