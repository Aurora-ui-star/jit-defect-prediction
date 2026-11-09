"""A3 仓库级风险阈值接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.offline.inference import persist_predictions
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"


def _seed(session: Session) -> tuple[Repository, Commit, Prediction]:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="a" * 40,
        author="alice",
        committed_at=datetime(2026, 1, 1),
    )
    model = ModelRun(name="logistic-1-1", model_type="logistic")
    session.add_all([commit, model])
    session.flush()
    prediction = Prediction(
        commit_id=commit.id,
        model_run_id=model.id,
        risk_probability=0.6,
        risk_level="MEDIUM",
    )
    session.add(prediction)
    session.commit()
    return repository, commit, prediction


def test_repository_payload_exposes_default_thresholds(client, session: Session) -> None:
    repository, _, _ = _seed(session)

    data = client.get(f"/api/v1/repositories/{repository.id}").json()["data"]

    assert data["threshold_high"] == 0.7
    assert data["threshold_medium"] == 0.3


def test_update_threshold_regrades_existing_predictions(client, session: Session) -> None:
    repository, _, prediction = _seed(session)

    data = client.put(
        f"/api/v1/repositories/{repository.id}/threshold",
        json={"high": 0.5, "medium": 0.3},
    ).json()["data"]

    assert data["regraded"] == 1
    session.expire_all()
    assert session.get(Prediction, prediction.id).risk_level == "HIGH"


def test_update_threshold_rejects_medium_above_high(client, session: Session) -> None:
    repository, _, _ = _seed(session)

    response = client.put(
        f"/api/v1/repositories/{repository.id}/threshold",
        json={"high": 0.3, "medium": 0.5},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "THRESHOLD_INVALID"


def test_update_threshold_unknown_repository(client) -> None:
    response = client.put("/api/v1/repositories/9999/threshold", json={"high": 0.5, "medium": 0.3})

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_persist_predictions_uses_repository_thresholds(session: Session) -> None:
    repository, commit, _ = _seed(session)
    model = ModelRun(name="logistic-repo", model_type="logistic", repository_id=repository.id)
    session.add(model)
    session.flush()

    persist_predictions(session, model, [(commit.id, 0.55)], high=0.5, medium=0.3)

    prediction = (
        session.query(Prediction).filter_by(model_run_id=model.id, commit_id=commit.id).one()
    )
    assert prediction.risk_level == "HIGH"


def test_thresholds_fall_back_to_global_settings(session: Session) -> None:
    from app.core.config import get_settings
    from app.services.thresholds import thresholds_for

    settings = get_settings()
    repository = RepositoryRepo(session).upsert("https://github.com/a/fallback")
    session.commit()

    assert thresholds_for(repository) == (
        float(settings.risk_threshold_high),
        float(settings.risk_threshold_medium),
    )


def test_thresholds_prefer_repository_override(session: Session) -> None:
    from app.services.thresholds import thresholds_for

    repository = RepositoryRepo(session).upsert("https://github.com/a/override")
    repository.threshold_high = 0.6
    repository.threshold_medium = 0.2
    session.commit()

    assert thresholds_for(repository) == (0.6, 0.2)
