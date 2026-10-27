"""仓库详情接口测试（GET /api/v1/repositories/{id}）。

覆盖正常返回、不存在仓库的 404，以及详情页需要的提交数与高风险数统计。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.repositories import CommitRepo, RepositoryRepo

URL = "https://github.com/apache/activemq"


def _create(client) -> dict:
    response = client.post("/api/v1/repositories", json={"url": URL, "max_commits": 500})
    assert response.status_code == 201
    return response.json()["data"]


def test_repository_detail_returns_same_shape_as_list(client) -> None:
    """详情与列表项同构，前端详情页可直接复用渲染逻辑。"""
    created = _create(client)

    body = client.get(f"/api/v1/repositories/{created['id']}").json()

    assert body["code"] == 0
    data = body["data"]
    assert data["id"] == created["id"]
    assert data["url"] == URL
    assert data["status"] == "QUEUED"
    assert data["commits"] == 0
    assert data["high_risk_commits"] == 0
    assert set(data) == set(created)


def test_repository_detail_unknown_id_returns_not_found(client) -> None:
    response = client.get("/api/v1/repositories/9999")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"
    assert response.json()["data"] is None


def test_repository_detail_includes_progress_and_risk_counts(client, session: Session) -> None:
    """详情页要展示解析规模与高风险规模，统计口径与 API-02 一致。"""
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    model_run = ModelRun(name="logistic", model_type="logistic", is_active=True)
    session.add(model_run)
    session.commit()

    commit_repo = CommitRepo(session)
    for index, level in enumerate(["HIGH", "LOW"], start=1):
        commit = commit_repo.upsert(
            Commit(
                repository_id=repository.id,
                commit_hash=f"{index:040d}",
                author="tester",
                committed_at=datetime(2026, 1, index),
            )
        )
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model_run.id,
                risk_probability=0.9 if level == "HIGH" else 0.1,
                risk_level=level,
            )
        )
    session.commit()

    data = client.get(f"/api/v1/repositories/{repository.id}").json()["data"]

    assert data["commits"] == 2
    assert data["high_risk_commits"] == 1


def test_repository_detail_rejects_invalid_id(client) -> None:
    """id 必须为正整数，0 或负数属于非法路径参数。"""
    assert client.get("/api/v1/repositories/0").status_code == 422
    assert client.get("/api/v1/repositories/-1").status_code == 422
