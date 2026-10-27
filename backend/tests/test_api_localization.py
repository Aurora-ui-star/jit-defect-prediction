"""API-09 行级定位接口测试（任务 7.12）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"
HASH = "a" * 40


def _seed(
    session: Session,
    *,
    top_factors: list[dict] | None = None,
    with_prediction: bool = True,
):
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    model = ModelRun(name="logistic", model_type="logistic", auc=0.8, is_active=True)
    session.add(model)
    session.commit()

    commit = Commit(
        repository_id=repository.id,
        commit_hash=HASH,
        author="tester",
        committed_at=datetime(2026, 1, 1),
        changed_lines={"core/a.py": [[1, 3]]},
    )
    session.add(commit)
    session.flush()

    if with_prediction:
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=0.9,
                risk_level="HIGH",
                top_factors=top_factors
                if top_factors is not None
                else [
                    {
                        "feature": "LA 新增代码行数",
                        "value": 3,
                        "contribution": 0.2,
                        "description": "x",
                    }
                ],
            )
        )
    session.commit()
    return commit


def test_localization_returns_ranked_changed_lines(client, session: Session) -> None:
    _seed(session)

    body = client.get(f"/api/v1/commits/{HASH}/localization").json()["data"]

    assert body["available"] is True
    assert body["commit_hash"] == HASH
    assert "不代表该行存在缺陷" in body["note"]
    assert len(body["lines"]) == 3
    assert [item["line"] for item in body["lines"]] == [1, 2, 3]
    assert body["lines"][0]["level"] == "HIGH"
    assert body["lines"][0]["score"] == 1.0


def test_localization_without_attribution_returns_reason(client, session: Session) -> None:
    _seed(session, top_factors=[])

    response = client.get(f"/api/v1/commits/{HASH}/localization")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["available"] is False
    assert data["lines"] == []
    assert data["reason"]


def test_localization_commit_not_found(client) -> None:
    response = client.get(f"/api/v1/commits/{'b' * 40}/localization")

    assert response.status_code == 404
    assert response.json()["code"] == "COMMIT_NOT_FOUND"


def test_localization_without_prediction_returns_not_ready(client, session: Session) -> None:
    _seed(session, with_prediction=False)

    response = client.get(f"/api/v1/commits/{HASH}/localization")

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"
