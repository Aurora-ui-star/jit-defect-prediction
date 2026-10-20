"""API-05 缺陷引入趋势测试。"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository, TaskStatus
from app.repositories import CommitRepo, RepositoryRepo
from app.services.trend import MAX_MONTHS, build_trend


def _seed(session: Session, url: str = "https://github.com/apache/activemq") -> Repository:
    repo = RepositoryRepo(session).upsert(url)
    repo.status = TaskStatus.DONE.value
    session.commit()
    return repo


def _add_commit(
    session: Session,
    repository: Repository,
    *,
    day: int,
    month: int,
    year: int = 2026,
    is_defect: bool | None = None,
    hash_seed: int = 0,
) -> Commit:
    commit = CommitRepo(session).upsert(
        Commit(
            repository_id=repository.id,
            commit_hash=f"{hash_seed:040d}",
            author="tester",
            committed_at=datetime(year, month, day),
            is_defect_introducing=is_defect,
        )
    )
    session.commit()
    return commit


def test_trend_aggregates_commits_by_month(client, session: Session) -> None:
    repo = _seed(session)
    _add_commit(session, repo, month=1, day=5, is_defect=True, hash_seed=1)
    _add_commit(session, repo, month=1, day=9, is_defect=False, hash_seed=2)
    _add_commit(session, repo, month=2, day=3, is_defect=True, hash_seed=3)

    body = client.get(f"/api/v1/repositories/{repo.id}/trend").json()["data"]

    points = {point["period"]: point for point in body["points"]}
    assert points["2026-01"]["commits"] == 2
    assert points["2026-01"]["defect_commits"] == 1
    assert points["2026-01"]["defect_rate"] == 0.5
    assert points["2026-02"]["commits"] == 1
    assert points["2026-02"]["defect_commits"] == 1


def test_trend_fills_empty_months_with_zero(client, session: Session) -> None:
    """中间没有提交的月份要补 0，否则折线会把断档画成连续下滑。"""
    repo = _seed(session)
    _add_commit(session, repo, month=1, day=5, is_defect=False, hash_seed=1)
    _add_commit(session, repo, month=4, day=5, is_defect=False, hash_seed=2)

    body = client.get(f"/api/v1/repositories/{repo.id}/trend").json()["data"]

    assert [point["period"] for point in body["points"]] == [
        "2026-01",
        "2026-02",
        "2026-03",
        "2026-04",
    ]
    assert body["points"][1]["commits"] == 0
    assert body["points"][1]["defect_rate"] == 0


def test_trend_returns_empty_points_without_commits(client, session: Session) -> None:
    repo = _seed(session)

    body = client.get(f"/api/v1/repositories/{repo.id}/trend").json()["data"]

    assert body["points"] == []
    assert body["summary"]["total_commits"] == 0
    assert body["summary"]["defect_rate"] == 0
    assert body["summary"]["defect_rate_delta"] is None


def test_trend_counts_high_risk_commits(client, session: Session) -> None:
    repo = _seed(session)
    model_run = ModelRun(name="logistic_regression", model_type="classic_ml", is_active=True)
    session.add(model_run)
    session.commit()

    high = _add_commit(session, repo, month=3, day=1, is_defect=True, hash_seed=1)
    low = _add_commit(session, repo, month=3, day=2, is_defect=False, hash_seed=2)
    session.add_all(
        [
            Prediction(
                commit_id=high.id,
                model_run_id=model_run.id,
                risk_probability=0.91,
                risk_level="HIGH",
            ),
            Prediction(
                commit_id=low.id,
                model_run_id=model_run.id,
                risk_probability=0.11,
                risk_level="LOW",
            ),
        ]
    )
    session.commit()

    body = client.get(f"/api/v1/repositories/{repo.id}/trend").json()["data"]

    assert body["summary"]["high_risk_commits"] == 1
    assert body["summary"]["high_risk_share"] == 0.5
    assert body["points"][0]["high_risk_commits"] == 1


def test_trend_summary_totals_match_points(client, session: Session) -> None:
    repo = _seed(session)
    for index, month in enumerate([1, 1, 2, 5], start=1):
        _add_commit(session, repo, month=month, day=index, is_defect=index % 2 == 0, hash_seed=index)

    body = client.get(f"/api/v1/repositories/{repo.id}/trend").json()["data"]

    assert body["summary"]["total_commits"] == sum(p["commits"] for p in body["points"])
    assert body["summary"]["defect_commits"] == sum(
        p["defect_commits"] for p in body["points"]
    )


def test_trend_respects_months_window(client, session: Session) -> None:
    repo = _seed(session)
    for month in (1, 2, 3, 4):
        _add_commit(session, repo, month=month, day=1, is_defect=False, hash_seed=month)

    body = client.get(
        f"/api/v1/repositories/{repo.id}/trend", params={"months": 2}
    ).json()["data"]

    assert [point["period"] for point in body["points"]] == ["2026-03", "2026-04"]


def test_trend_rejects_months_out_of_range(client, session: Session) -> None:
    repo = _seed(session)

    too_many = client.get(
        f"/api/v1/repositories/{repo.id}/trend", params={"months": MAX_MONTHS + 1}
    )
    zero = client.get(f"/api/v1/repositories/{repo.id}/trend", params={"months": 0})

    assert too_many.status_code == 422
    assert zero.status_code == 422


def test_trend_unknown_repository_returns_not_found(client) -> None:
    response = client.get("/api/v1/repositories/9999/trend")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_defect_rate_delta_compares_last_two_months(session: Session) -> None:
    repo = _seed(session)
    # 1 月：2 条提交 0 条缺陷；2 月：2 条提交 1 条缺陷 → 比例由 0 升到 0.5
    _add_commit(session, repo, month=1, day=1, is_defect=False, hash_seed=1)
    _add_commit(session, repo, month=1, day=2, is_defect=False, hash_seed=2)
    _add_commit(session, repo, month=2, day=1, is_defect=True, hash_seed=3)
    _add_commit(session, repo, month=2, day=2, is_defect=False, hash_seed=4)

    summary = build_trend(session, repo)

    assert summary.defect_rate_delta == pytest.approx(0.5, abs=1e-4)


def test_commits_without_defect_label_count_as_not_defect(client, session: Session) -> None:
    """未标注（is_defect_introducing 为 None）的提交不计入缺陷引入。"""
    repo = _seed(session)
    _add_commit(session, repo, month=6, day=1, is_defect=None, hash_seed=1)

    body = client.get(f"/api/v1/repositories/{repo.id}/trend").json()["data"]

    assert body["points"][0]["commits"] == 1
    assert body["points"][0]["defect_commits"] == 0


def test_trend_window_is_calendar_months_not_months_with_commits(
    client, session: Session
) -> None:
    """months=3 表示「最近 3 个自然月」，不能因为中间空月就返回更多点。

    若按「最近 N 个有提交的月」切窗口，2025-01 与 2026-12 这种跨年空档
    会补出十几个点，且窗口外的提交被静默丢弃。
    """
    repo = _seed(session)
    _add_commit(session, repo, year=2025, month=1, day=5, is_defect=False, hash_seed=1)
    _add_commit(session, repo, year=2026, month=11, day=5, is_defect=True, hash_seed=2)
    _add_commit(session, repo, year=2026, month=12, day=5, is_defect=False, hash_seed=3)

    body = client.get(
        f"/api/v1/repositories/{repo.id}/trend", params={"months": 3}
    ).json()["data"]

    assert [point["period"] for point in body["points"]] == [
        "2026-10",
        "2026-11",
        "2026-12",
    ]
    # 2025-01 在窗口外，不应计入汇总
    assert body["summary"]["total_commits"] == 2


def test_trend_window_starts_at_first_commit_when_history_is_short(
    client, session: Session
) -> None:
    """仓库历史短于窗口时，从最早提交月开始，不补出早于仓库存在的空月。"""
    repo = _seed(session)
    _add_commit(session, repo, month=3, day=1, is_defect=False, hash_seed=1)
    _add_commit(session, repo, month=4, day=1, is_defect=False, hash_seed=2)

    body = client.get(
        f"/api/v1/repositories/{repo.id}/trend", params={"months": 12}
    ).json()["data"]

    assert [point["period"] for point in body["points"]] == ["2026-03", "2026-04"]
