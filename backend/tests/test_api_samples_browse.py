"""B3 数据集浏览与统计接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES, FeatureVector
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"


def _seed(session: Session) -> Repository:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    rows = [
        ("c1", True, 1, "kamei14"),
        ("c2", False, 2, "kamei14"),
        ("c3", None, 3, "kamei14"),
    ]
    for index, (_, label, day, feature_set) in enumerate(rows, start=1):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040d}",
            author=f"dev{index}",
            committed_at=datetime(2026, 1, day),
            is_defect_introducing=label,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                f3_nf=index,
                f5_la=index * 10,
                feature_set=feature_set,
            )
        )
    session.commit()
    return repository


def test_samples_returns_paged_rows(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(f"/api/v1/repositories/{repository.id}/samples").json()["data"]

    assert data["total"] == 3
    assert data["page"] == 1
    assert len(data["items"]) == 3
    first = data["items"][0]
    assert first["commit_hash"] == f"{1:040d}"
    assert first["author"] == "dev1"
    assert first["label"] is True
    assert set(first["features"]) == set(FEATURE_NAMES)


def test_samples_pagination(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(
        f"/api/v1/repositories/{repository.id}/samples", params={"page": 2, "size": 2}
    ).json()["data"]

    assert data["total"] == 3
    assert data["page"] == 2
    assert len(data["items"]) == 1


def test_samples_labeled_only(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(
        f"/api/v1/repositories/{repository.id}/samples", params={"labeled_only": "true"}
    ).json()["data"]

    assert data["total"] == 2
    assert all(item["label"] is not None for item in data["items"])


def test_samples_invalid_feature_set(client, session: Session) -> None:
    repository = _seed(session)

    response = client.get(
        f"/api/v1/repositories/{repository.id}/samples", params={"feature_set": "bad"}
    )

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_FEATURE_SET"


def test_sample_stats(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]

    assert data == {
        "feature_set": "kamei14",
        "total": 3,
        "labeled": 2,
        "defects": 1,
        "positive_rate": 0.5,
        "duplicates": 0,
        "missing": 0,
        "inconsistent": 0,
        "last_cleaning_at": None,
    }


def test_sample_stats_positive_rate_is_null_without_labels(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    data = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]

    assert data["labeled"] == 0
    assert data["positive_rate"] is None


def test_sample_stats_unknown_repository(client) -> None:
    response = client.get("/api/v1/repositories/9999/sample-stats")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_samples_kamei14_view_includes_semantic_rows(client, session: Session) -> None:
    """只算过语义特征的仓库，在「纯专家」视图下也应能看到 14 维样本。"""
    repository = RepositoryRepo(session).upsert("https://github.com/a/semantic-only")
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="e" * 40,
        author="dev",
        committed_at=datetime(2026, 1, 1),
        is_defect_introducing=True,
    )
    session.add(commit)
    session.flush()
    session.add(
        FeatureVector(
            commit_id=commit.id,
            feature_set="kamei14+semantic",
            semantic_vector=[0.1, 0.2],
            f14_nuc=3,
        )
    )
    session.commit()

    data = client.get(
        f"/api/v1/repositories/{repository.id}/samples",
        params={"feature_set": "kamei14"},
    ).json()["data"]

    assert data["total"] == 1
