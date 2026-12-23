"""A4 数据清洗与特征分布接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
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
    assert data["inconsistent"] == 2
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


def test_stats_counts_missing_and_drop_missing(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert("https://github.com/demo/missing-feature")
    session.commit()
    for index in range(2):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{800 + index:040x}",
            author="alice",
            committed_at=datetime(2026, 4, index + 1),
            is_defect_introducing=index % 2 == 0,
        )
        session.add(commit)
        session.flush()
        vector = FeatureVector(commit_id=commit.id, f5_la=10 + index)
        session.add(vector)
        session.flush()
        if index == 0:
            # 列默认值会把 None 变成 0，插入后再置空才是真正的缺失
            vector.f5_la = None
    session.commit()

    before = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]
    assert before["missing"] == 1

    cleaned = client.post(
        f"/api/v1/repositories/{repository.id}/clean",
        json={"steps": ["drop_missing"]},
    ).json()["data"]

    assert cleaned["before"]["total"] == 2
    assert cleaned["after"]["total"] == 1


def test_clean_unknown_repository(client) -> None:
    response = client.post("/api/v1/repositories/9999/clean", json={"steps": ["dedupe"]})

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_stats_counts_label_conflicts(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(f"/api/v1/repositories/{repository.id}/sample-stats").json()["data"]

    # a1 与 a2 的 14 维特征完全一致、标注却相反，属于标签噪声，两条都要排除
    assert data["inconsistent"] == 2


def test_clean_resolve_inconsistent_excludes_conflicting_sample(client, session: Session) -> None:
    repository = _seed(session)

    data = client.post(
        f"/api/v1/repositories/{repository.id}/clean",
        json={"steps": ["resolve_inconsistent"]},
    ).json()["data"]

    assert data["before"]["inconsistent"] == 2
    assert data["after"]["inconsistent"] == 0
    assert data["after"]["total"] == 1

    rows = client.get(f"/api/v1/repositories/{repository.id}/samples").json()["data"]
    assert [row["commit_hash"][-1] for row in rows["items"]] == ["3"]


def _seed_semantic(session: Session) -> Repository:
    """只存 768 维语义向量的仓库：语义口径下才有样本。"""
    repository = RepositoryRepo(session).upsert("https://github.com/demo/semantic-only")
    repository.feature_sets = ["semantic"]
    session.commit()
    for index in range(2):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index + 1:040x}",
            author="alice",
            committed_at=datetime(2026, 5, index + 1),
            is_defect_introducing=index % 2 == 0,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                feature_set="semantic",
                semantic_vector=[0.1, 0.2],
            )
        )
    session.commit()
    return repository


def test_semantic_view_lists_semantic_vector_without_expert_columns(
    client, session: Session
) -> None:
    repository = _seed_semantic(session)

    stats = client.get(
        f"/api/v1/repositories/{repository.id}/sample-stats",
        params={"feature_set": "semantic"},
    ).json()["data"]
    assert stats["total"] == 2
    assert stats["feature_set"] == "semantic"
    assert stats["missing"] == 0

    rows = client.get(
        f"/api/v1/repositories/{repository.id}/samples",
        params={"feature_set": "semantic"},
    ).json()["data"]
    assert rows["feature_set"] == "semantic"
    assert [row["features"] for row in rows["items"]] == [
        {"s0": 0.1, "s1": 0.2},
        {"s0": 0.1, "s1": 0.2},
    ]
    assert [row["semantic_vector"] for row in rows["items"]] == [[0.1, 0.2], [0.1, 0.2]]
    assert all(row["feature_set"] == "semantic" for row in rows["items"])


def test_semantic_cleaning_and_distribution_use_semantic_tuple(client, session: Session) -> None:
    repository = _seed_semantic(session)

    cleaned = client.post(
        f"/api/v1/repositories/{repository.id}/clean",
        json={"steps": ["dedupe"], "feature_set": "semantic"},
    ).json()["data"]
    assert cleaned["feature_set"] == "semantic"
    assert cleaned["before"]["total"] == 2
    assert cleaned["after"]["total"] == 1

    before = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "s0", "stage": "before", "feature_set": "semantic"},
    ).json()["data"]
    assert before["available"] is True
    assert before["feature_set"] == "semantic"
    assert sum(bucket["count"] for bucket in before["bins"]) == 2

    after = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "s0", "stage": "after", "feature_set": "semantic"},
    ).json()["data"]
    assert after["available"] is True
    assert sum(bucket["count"] for bucket in after["bins"]) == 1


def test_semantic_view_rejects_expert_feature(client, session: Session) -> None:
    repository = _seed_semantic(session)

    response = client.get(
        f"/api/v1/repositories/{repository.id}/feature-distribution",
        params={"feature": "f1_ns", "stage": "before", "feature_set": "semantic"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "FEATURE_UNKNOWN"
