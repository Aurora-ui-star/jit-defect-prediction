"""API-04 提交详情返回提交元数据的测试。

对应功能说明第 12 项：展示改动规模、涉及文件、作者、提交时间等提交信息。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Commit, FeatureVector, ModelRun, Prediction, RiskLevel
from app.repositories import (
    CommitRepo,
    FeatureVectorRepo,
    ModelRunRepo,
    PredictionRepo,
    RepositoryRepo,
)

URL = "https://github.com/apache/activemq"
COMMITTED_AT = datetime(2026, 9, 18, 10, 24)
HASH = "a" * 40


def test_commit_detail_includes_commit_metadata(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert(URL, max_commits=2000)
    session.commit()
    commit = CommitRepo(session).upsert(
        Commit(
            repository_id=repository.id,
            commit_hash=HASH,
            author="zhangsan",
            committed_at=COMMITTED_AT,
            lines_added=12,
            lines_deleted=3,
            files_changed=2,
        )
    )
    session.commit()
    FeatureVectorRepo(session).upsert(FeatureVector(commit_id=commit.id, f1_ns=2, f5_la=12))
    model = ModelRunRepo(session).add(
        ModelRun(name="rf-v1", model_type="random_forest", is_active=True)
    )
    session.commit()
    PredictionRepo(session).upsert(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.92,
            risk_level=RiskLevel.HIGH.value,
        )
    )
    session.commit()

    response = client.get(f"/api/v1/commits/{HASH}")

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["commit_hash"] == HASH
    assert data["author"] == "zhangsan"
    assert data["committed_at"].startswith("2026-09-18T10:24")
    assert data["lines_added"] == 12
    assert data["lines_deleted"] == 3
    assert data["files_changed"] == 2
    assert data["risk_level"] == "HIGH"
    assert data["features"]["f1_ns"] == 2
