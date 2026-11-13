"""按模块风险分布测试（任务 7.10）。

覆盖：多模块提交按模块各计一次、根目录模块、排序、空分布、仓库不存在、
无生效模型，以及跨仓库隔离。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"


def _model(session: Session, *, active: bool = True) -> ModelRun:
    model = ModelRun(name="logistic", model_type="logistic", auc=0.8, is_active=active)
    session.add(model)
    session.commit()
    return model


def _add_repo(
    session: Session,
    model: ModelRun,
    rows: list[tuple[list[str] | None, str]],
    *,
    url: str = URL,
) -> Repository:
    """造一个仓库，rows 为 (模块列表, 风险等级) 的提交序列。"""
    repository = RepositoryRepo(session).upsert(url)
    session.commit()

    for index, (modules, level) in enumerate(rows, start=1):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040d}",
            author="tester",
            committed_at=datetime(2026, 1, 1 + index),
            modules=modules,
        )
        session.add(commit)
        session.flush()
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=0.9 if level == "HIGH" else 0.2,
                risk_level=level,
            )
        )
    session.commit()
    return repository


def test_distribution_counts_multi_module_commit_in_each_module(client, session: Session) -> None:
    model = _model(session)
    repository = _add_repo(
        session,
        model,
        [
            (["core"], "HIGH"),
            (["core", "web"], "LOW"),
            (["web"], "HIGH"),
            (None, "HIGH"),  # 旧记录：没有模块信息，不参与分布
        ],
    )

    body = client.get(f"/api/v1/repositories/{repository.id}/risk-distribution").json()["data"]

    assert body["model_run_id"] == model.id
    by_module = {item["module"]: item for item in body["modules"]}
    assert set(by_module) == {"core", "web"}
    # 一次提交同时改 core 与 web → 两边各计一次
    assert by_module["core"] == {
        "module": "core",
        "commits": 2,
        "high_risk_commits": 1,
        "high_risk_share": 0.5,
    }
    assert by_module["web"]["commits"] == 2
    assert by_module["web"]["high_risk_commits"] == 1


def test_distribution_orders_by_commit_count(client, session: Session) -> None:
    model = _model(session)
    repository = _add_repo(
        session,
        model,
        [(["(root)"], "LOW"), (["(root)"], "LOW"), (["(root)"], "LOW"), (["core"], "HIGH")],
    )

    path = f"/api/v1/repositories/{repository.id}/risk-distribution"
    modules = client.get(path).json()["data"]["modules"]

    assert [item["module"] for item in modules] == ["(root)", "core"]
    assert modules[0]["commits"] == 3
    assert modules[1]["high_risk_share"] == 1.0


def test_distribution_ignores_other_repositories(client, session: Session) -> None:
    model = _model(session)
    repository = _add_repo(session, model, [(["core"], "HIGH")])
    _add_repo(
        session,
        model,
        [(["core"], "HIGH"), (["core"], "HIGH")],
        url="https://github.com/apache/lucene",
    )

    body = client.get(f"/api/v1/repositories/{repository.id}/risk-distribution").json()["data"]

    assert body["modules"] == [
        {"module": "core", "commits": 1, "high_risk_commits": 1, "high_risk_share": 1.0}
    ]


def test_distribution_empty_without_predictions(client, session: Session) -> None:
    _model(session)
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    response = client.get(f"/api/v1/repositories/{repository.id}/risk-distribution")

    assert response.status_code == 200
    assert response.json()["data"]["modules"] == []


def test_distribution_unknown_repository_returns_not_found(client) -> None:
    response = client.get("/api/v1/repositories/9999/risk-distribution")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_distribution_uses_latest_prediction_model(client, session: Session) -> None:
    """模型即使未生效，只要是最近一次预测，分布统计也照常出结果。"""
    model = _model(session, active=False)
    repository = _add_repo(session, model, [(["core"], "HIGH")])

    response = client.get(f"/api/v1/repositories/{repository.id}/risk-distribution")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["model_run_id"] == model.id
    assert data["model_scope"] == "global"


def test_distribution_does_not_treat_medium_as_high(client, session: Session) -> None:
    model = _model(session)
    repository = _add_repo(session, model, [(["core"], "MEDIUM"), (["core"], "LOW")])

    path = f"/api/v1/repositories/{repository.id}/risk-distribution"
    modules = client.get(path).json()["data"]["modules"]

    assert modules[0]["commits"] == 2
    assert modules[0]["high_risk_commits"] == 0
    assert modules[0]["high_risk_share"] == 0.0
