"""B4 SZZ 溯源与标签分布接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"
HASH = "a" * 40

FIX_COMMITS = [
    {
        "commit_hash": "b" * 40,
        "committed_at": "2026-03-01T10:00:00",
        "author": "bob",
        "changed_lines": 12,
    }
]


def _seed(session: Session) -> Repository:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash=HASH,
            author="alice",
            committed_at=datetime(2026, 2, 1, 10, 0),
            is_defect_introducing=True,
            defect_type="空指针",
            szz_fix_commits=FIX_COMMITS,
        )
    )
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash="c" * 40,
            author="carol",
            committed_at=datetime(2026, 2, 2, 10, 0),
            is_defect_introducing=False,
        )
    )
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash="d" * 40,
            author="dave",
            committed_at=datetime(2025, 12, 31, 10, 0),
            is_defect_introducing=None,
        )
    )
    session.commit()
    return repository


def test_szz_trace_returns_fix_chain(client, session: Session) -> None:
    _seed(session)

    data = client.get(f"/api/v1/commits/{HASH}/szz").json()["data"]

    assert data["labeled"] is True
    assert data["is_defect_introducing"] is True
    assert data["defect_type"] == "空指针"
    assert data["fix_commits"] == FIX_COMMITS


def test_szz_trace_without_chain_returns_empty(client, session: Session) -> None:
    _seed(session)

    data = client.get(f"/api/v1/commits/{'c' * 40}/szz").json()["data"]

    assert data["labeled"] is True
    assert data["is_defect_introducing"] is False
    assert data["fix_commits"] == []


def test_szz_trace_commit_not_found(client) -> None:
    response = client.get(f"/api/v1/commits/{'e' * 40}/szz")

    assert response.status_code == 404
    assert response.json()["code"] == "COMMIT_NOT_FOUND"


def test_label_stats_by_year(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(
        f"/api/v1/repositories/{repository.id}/label-stats", params={"granularity": "year"}
    ).json()["data"]

    assert data["granularity"] == "year"
    assert [bucket["period"] for bucket in data["buckets"]] == ["2025", "2026"]
    stats_2025, stats_2026 = data["buckets"]
    assert stats_2025["total"] == 1
    assert stats_2025["labeled"] == 0
    assert stats_2025["positive_rate"] is None
    assert stats_2026["total"] == 2
    assert stats_2026["labeled"] == 2
    assert stats_2026["defects"] == 1
    assert stats_2026["positive_rate"] == 0.5


def test_label_stats_by_month(client, session: Session) -> None:
    repository = _seed(session)

    data = client.get(
        f"/api/v1/repositories/{repository.id}/label-stats", params={"granularity": "month"}
    ).json()["data"]

    assert [bucket["period"] for bucket in data["buckets"]] == ["2025-12", "2026-02"]


def test_label_stats_unknown_repository(client) -> None:
    response = client.get("/api/v1/repositories/9999/label-stats")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"
