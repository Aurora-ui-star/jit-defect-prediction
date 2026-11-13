"""API-05 周粒度与高风险口径测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Commit, ModelRun, Prediction, RiskLevel
from app.repositories import CommitRepo, ModelRunRepo, PredictionRepo, RepositoryRepo

URL = "https://github.com/apache/activemq"


def _seed_repository(session: Session):
    repository = RepositoryRepo(session).upsert(URL, max_commits=2000)
    session.commit()
    return repository


def _add_commit(
    session: Session,
    repository,
    when: datetime,
    *,
    defect: bool | None = None,
) -> Commit:
    commit = CommitRepo(session).upsert(
        Commit(
            repository_id=repository.id,
            commit_hash=f"{int(when.timestamp()):040x}",
            committed_at=when,
            is_defect_introducing=defect,
        )
    )
    session.commit()
    return commit


def _add_model(session: Session, name: str, *, active: bool) -> ModelRun:
    model = ModelRunRepo(session).add(
        ModelRun(name=name, model_type="random_forest", is_active=active)
    )
    session.commit()
    return model


def _add_prediction(session: Session, commit: Commit, model: ModelRun, level: RiskLevel) -> None:
    PredictionRepo(session).upsert(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.9,
            risk_level=level.value,
        )
    )
    session.commit()


def _trend(client, repository_id: int, query: str = "") -> dict:
    response = client.get(f"/api/v1/repositories/{repository_id}/trend{query}")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_weekly_granularity_buckets_by_iso_week(client, session: Session) -> None:
    repository = _seed_repository(session)
    _add_commit(session, repository, datetime(2026, 1, 5, 9, 0), defect=True)
    _add_commit(session, repository, datetime(2026, 1, 7, 9, 0), defect=False)
    _add_commit(session, repository, datetime(2026, 1, 12, 9, 0), defect=True)

    data = _trend(client, repository.id, "?granularity=week&weeks=4")

    assert data["granularity"] == "week"
    assert data["window"] == 4
    periods = [point["period"] for point in data["points"]]
    assert periods[-2:] == ["2026-W02", "2026-W03"]
    assert data["points"][-2]["commits"] == 2
    assert data["points"][-2]["defect_commits"] == 1
    assert data["points"][-1]["commits"] == 1


def test_weekly_window_limits_points(client, session: Session) -> None:
    repository = _seed_repository(session)
    _add_commit(session, repository, datetime(2026, 1, 5, 9, 0))
    _add_commit(session, repository, datetime(2026, 1, 26, 9, 0))

    data = _trend(client, repository.id, "?granularity=week&weeks=1")

    assert len(data["points"]) == 1
    assert data["points"][0]["period"] == "2026-W05"


def test_monthly_granularity_is_the_default(client, session: Session) -> None:
    repository = _seed_repository(session)
    _add_commit(session, repository, datetime(2026, 1, 5, 9, 0))

    data = _trend(client, repository.id)

    assert data["granularity"] == "month"
    assert data["points"][-1]["period"] == "2026-01"


def test_high_risk_counts_only_the_active_model(client, session: Session) -> None:
    repository = _seed_repository(session)
    old_commit = _add_commit(session, repository, datetime(2026, 1, 5, 9, 0))
    new_commit = _add_commit(session, repository, datetime(2026, 1, 6, 9, 0))
    retired = _add_model(session, "retired", active=False)
    active = _add_model(session, "active", active=True)

    _add_prediction(session, old_commit, retired, RiskLevel.HIGH)
    _add_prediction(session, old_commit, active, RiskLevel.LOW)
    _add_prediction(session, new_commit, active, RiskLevel.HIGH)

    data = _trend(client, repository.id, "?months=1")

    assert data["summary"]["high_risk_commits"] == 1


def test_trend_follows_latest_prediction_model(client, session: Session) -> None:
    """模型即使未生效，只要是该仓库最近一次预测，趋势也统计它的结果。"""
    repository = _seed_repository(session)
    commit = _add_commit(session, repository, datetime(2026, 1, 5, 9, 0))
    retired = _add_model(session, "retired", active=False)
    _add_prediction(session, commit, retired, RiskLevel.HIGH)

    data = _trend(client, repository.id, "?months=1")

    assert data["summary"]["high_risk_commits"] == 1
    assert data["model_run_id"] == retired.id


def test_weeks_out_of_range_is_rejected(client, session: Session) -> None:
    repository = _seed_repository(session)

    response = client.get(f"/api/v1/repositories/{repository.id}/trend?granularity=week&weeks=999")

    assert response.status_code == 422
