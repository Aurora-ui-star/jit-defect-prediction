"""A4 数据清洗与特征分布接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureVector
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"


def _seed(session: Session) -> Repository:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    rows = [
        ("a1", True, 1, {"f3_nf": 3, "f5_la": 10}),
        ("a2", False, 2, {"f3_nf": 3, "f5_la": 10}),  # 与 a1 特征完全相同
        ("a3", True, 3, {"f3_nf": 5, "f5_la": 20}),
    ]
    for index, (_, label, day, features) in enumerate(rows, start=1):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040d}",
            author=f"dev{index}",
            committed_at=datetime(2026, 1, day),
            is_defect_introducing=label,
        )
        session.add(commit)
        session.flush()
        session.add(FeatureVector(commit_id=commit.id, **features))
    session.commit()
    return repository


def test_stats_reports_duplicates(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]

    assert data["total"] == 3
    assert data["duplicates"] == 1
    assert data["missing"] == 0
    assert data["inconsistent"] == 0
    assert data["last_cleaning_at"] is None


def test_clean_dedupe_marks_and_excludes(client, session: Session) -> None:
    repository = _seed(session)

    data = client.post(
        f"/api/v1/repositories/{repository.id}/clean", json={"steps": ["dedupe"]}
    ).json()["data"]

    assert data["steps"] == ["dedupe"]
    assert data["before"]["total"] == 3
    assert data["after"]["total"] == 2

    stats = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]
    assert stats["duplicates"] == 0
    assert stats["last_cleaning_at"]

    rows = client.get(f"/api/v1/repositories/{repository.id}/samples").json()["data"]
    assert rows["total"] == 2


def test_clean_rejects_unknown_step(client, session: Session) -> None:
    repository = _seed(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/clean", json={"steps": ["drop_columns"]}
    )

    assert response.status_code == 400
    assert response.json()["code"] == "CLEANING_OPTION_INVALID"


def test_clean_requires_non_empty_steps(client, session: Session) -> None:
    repository = _seed(session)

    response = client.post(f"/api/v1/repositories/{repository.id}/clean", json={"steps": []})

    assert response.status_code == 422


def test_distribution_before_and_after_share_edges(client, session: Session) -> None:
    repository = _seed(session)

    before = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "f5_la", "stage": "before"},
    ).json()["data"]
    assert before["available"] is True
    assert sum(bucket["count"] for bucket in before["bins"]) == 3

    after_clean = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "f5_la", "stage": "after"},
    ).json()["data"]
    assert after_clean["available"] is False
    assert after_clean["reason"]

    client.post(f"/api/v1/repositories/{repository.id}/clean", json={"steps": ["dedupe"]})
    after = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "f5_la", "stage": "after"},
    ).json()["data"]

    assert after["available"] is True
    assert [bucket["from"] for bucket in after["bins"]] == [b["from"] for b in before["bins"]]
    assert [bucket["to"] for bucket in after["bins"]] == [b["to"] for b in before["bins"]]


def test_distribution_unknown_feature(client, session: Session) -> None:
    repository = _seed(session)

    response = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "f99_unknown", "stage": "before"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "FEATURE_UNKNOWN"


def test_clean_unknown_repository(client) -> None:
    response = client.post("/api/v1/repositories/9999/clean", json={"steps": ["dedupe"]})

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def _seed_conflict(session: Session, repository: Repository) -> None:
    """给 a1 加一条与之相反的 SZZ 标注，制造冲突。"""
    dataset = Dataset(dataset_key="conflict-labels", name="冲突标注", sample_count=1)
    session.add(dataset)
    session.flush()
    session.add(
        DatasetSample(
            dataset_id=dataset.id,
            commit_hash="0000000000000000000000000000000000000001",
            is_defect_introducing=False,
        )
    )
    session.commit()


def test_stats_counts_label_conflicts(client, session: Session) -> None:
    repository = _seed(session)
    _seed_conflict(session, repository)

    data = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]

    assert data["inconsistent"] == 1


def test_clean_resolve_inconsistent_excludes_conflicting_sample(client, session: Session) -> None:
    repository = _seed(session)
    _seed_conflict(session, repository)

    data = client.post(
        f"/api/v1/repositories/{repository.id}/clean",
        json={"steps": ["resolve_inconsistent"]},
    ).json()["data"]

    assert data["before"]["inconsistent"] == 1
    assert data["after"]["inconsistent"] == 1
    assert data["after"]["total"] == 2

    rows = client.get(f"/api/v1/repositories/{repository.id}/samples").json()["data"]
    assert [row["commit_hash"][-1] for row in rows["items"]] == ["2", "3"]


def test_clean_normalize_records_before_and_after_statistics(client, session: Session) -> None:
    repository = _seed(session)

    data = client.post(
        f"/api/v1/repositories/{repository.id}/clean", json={"steps": ["normalize"]}
    ).json()["data"]

    normalization = data["normalization"]
    assert normalization["method"] == "min-max"
    assert normalization["scope"] == "all_included"
    assert normalization["samples"] == 3
    assert len(normalization["features"]) == 14

    scaled = normalization["features"]["f5_la"]
    assert scaled["min"] == 10.0
    assert scaled["max"] == 20.0
    assert scaled["mean_after"] < scaled["mean_before"]


def test_clean_normalize_without_samples_yields_no_bounds(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    data = client.post(
        f"/api/v1/repositories/{repository.id}/clean", json={"steps": ["normalize"]}
    ).json()["data"]

    assert data["normalization"]["samples"] == 0
    assert data["normalization"]["features"]["f5_la"]["min"] == 0.0


def test_clean_without_normalize_leaves_record_empty(client, session: Session) -> None:
    repository = _seed(session)

    data = client.post(
        f"/api/v1/repositories/{repository.id}/clean", json={"steps": ["dedupe"]}
    ).json()["data"]

    assert data["normalization"] is None
