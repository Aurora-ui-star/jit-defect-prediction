"""B6 提交文件 diff 接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"
HASH = "a" * 40

LINES = [
    {"line": 1, "type": "context", "content": "class A:", "in_change": False},
    {"line": 2, "type": "add", "content": "    pass", "in_change": True},
    {"line": 2, "type": "del", "content": "    return 1", "in_change": True},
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
            file_diffs={"core/a.py": LINES},
        )
    )
    session.commit()
    return repository


def test_diff_returns_lines(client, session: Session) -> None:
    _seed(session)

    data = client.get(f"/api/v1/commits/{HASH}/diff", params={"file": "core/a.py"}).json()["data"]

    assert data["available"] is True
    assert data["file"] == "core/a.py"
    assert data["lines"] == LINES


def test_diff_file_not_in_change(client, session: Session) -> None:
    _seed(session)

    data = client.get(f"/api/v1/commits/{HASH}/diff", params={"file": "other.py"}).json()["data"]

    assert data["available"] is False
    assert data["lines"] == []
    assert "不在本次提交" in data["reason"]


def test_diff_without_snapshot_hints_reanalysis(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash="b" * 40,
            author="bob",
            committed_at=datetime(2026, 2, 2, 10, 0),
        )
    )
    session.commit()

    data = client.get(f"/api/v1/commits/{'b' * 40}/diff", params={"file": "core/a.py"}).json()[
        "data"
    ]

    assert data["available"] is False
    assert "重新分析" in data["reason"]


def test_diff_commit_not_found(client) -> None:
    response = client.get(f"/api/v1/commits/{'c' * 40}/diff", params={"file": "core/a.py"})

    assert response.status_code == 404
    assert response.json()["code"] == "COMMIT_NOT_FOUND"
