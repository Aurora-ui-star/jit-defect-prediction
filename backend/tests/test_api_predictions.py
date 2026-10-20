"""API-03 查询风险提交列表 / API-04 查询提交详情测试（任务 7.3 / 7.4）。

覆盖：排序、筛选、分页越界、未就绪（PREDICTION_NOT_READY）、提交不存在
（COMMIT_NOT_FOUND）与 14 维特征/风险因素返回。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"


def _seed(
    session: Session,
    *,
    active: bool = True,
    predictions: int = 3,
) -> tuple[Repository, ModelRun]:
    """造一个仓库 + 模型 + 若干提交/预测。"""
    repository = RepositoryRepo(session).upsert(URL)
    model = ModelRun(
        name="rf-run",
        model_type="random_forest",
        feature_set=FeatureSet.KAMEI14.value,
        auc=0.88,
        is_active=active,
    )
    session.add(model)
    session.flush()

    base_time = datetime(2026, 9, 18, 10, 24)
    probabilities = [0.92, 0.45, 0.15][:predictions]
    for index, probability in enumerate(probabilities):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index + 1:040x}",
            author=f"dev{index}",
            committed_at=base_time + timedelta(days=index),
            lines_added=10,
            lines_deleted=2,
            files_changed=3,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                f3_nf=3,
                f6_ld=46,
                f4_entropy=0.77,
                feature_set=FeatureSet.KAMEI14.value,
            )
        )
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=probability,
                risk_level=RiskLevel.HIGH.value
                if probability >= 0.7
                else RiskLevel.MEDIUM.value
                if probability >= 0.3
                else RiskLevel.LOW.value,
                top_factors=[
                    {
                        "feature": "NF 修改文件数",
                        "value": 3,
                        "contribution": 0.82,
                        "description": "修改文件数偏多，缺陷引入可能性上升",
                    }
                ]
                if index == 0
                else None,
            )
        )
    session.commit()
    return repository, model


def _list(client, repository_id: int, **params):
    return client.get(f"/api/v1/repositories/{repository_id}/predictions", params=params)


def test_list_default_orders_by_risk_desc(client, session: Session) -> None:
    repository, model = _seed(session)

    body = _list(client, repository.id).json()

    assert body["code"] == 0
    data = body["data"]
    assert data["total"] == 3
    assert data["model_run_id"] == model.id
    assert [item["risk_probability"] for item in data["items"]] == [0.92, 0.45, 0.15]
    first = data["items"][0]
    assert set(first) == {
        "commit_hash",
        "author",
        "committed_at",
        "risk_probability",
        "risk_level",
    }
    assert first["risk_level"] == "HIGH"


def test_list_sort_by_time_desc(client, session: Session) -> None:
    repository, _ = _seed(session)

    data = _list(client, repository.id, sort="time_desc").json()["data"]

    times = [item["committed_at"] for item in data["items"]]
    assert times == sorted(times, reverse=True)


def test_list_filter_by_risk_level(client, session: Session) -> None:
    repository, _ = _seed(session)

    data = _list(client, repository.id, risk_level="HIGH").json()["data"]

    assert data["total"] == 1
    assert all(item["risk_level"] == "HIGH" for item in data["items"])


def test_list_filter_no_match_returns_empty(client, session: Session) -> None:
    # 造一个只有单条 LOW 预测的仓库，筛 HIGH 应无匹配。
    low_repo, model = _seed(session, predictions=1)
    # _seed 用概率 0.92（HIGH），改为 0.1（LOW）以制造无匹配场景。
    prediction = session.query(Prediction).filter_by(model_run_id=model.id).one()
    prediction.risk_probability = 0.1
    prediction.risk_level = RiskLevel.LOW.value
    session.commit()

    data = _list(client, low_repo.id, risk_level="HIGH").json()["data"]

    assert data["total"] == 0
    assert data["items"] == []


def test_list_page_beyond_total_is_empty(client, session: Session) -> None:
    repository, _ = _seed(session)

    data = _list(client, repository.id, page=5, size=20).json()["data"]

    assert data["items"] == []
    assert data["total"] == 3


def test_list_not_ready_without_active_model(client, session: Session) -> None:
    repository, _ = _seed(session, active=False)

    response = _list(client, repository.id)

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"


def test_list_not_ready_without_predictions(client, session: Session) -> None:
    repository, _ = _seed(session, predictions=0)

    response = _list(client, repository.id)

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"


def test_list_rejects_invalid_sort(client, session: Session) -> None:
    repository, _ = _seed(session)

    response = _list(client, repository.id, sort="bogus")

    assert response.status_code == 422


def test_commit_detail_returns_features_and_factors(client, session: Session) -> None:
    _seed(session)

    body = client.get("/api/v1/commits/" + f"{1:040x}").json()

    assert body["code"] == 0
    data = body["data"]
    assert data["commit_hash"] == f"{1:040x}"
    assert data["risk_probability"] == pytest.approx(0.92)
    assert data["risk_level"] == "HIGH"
    # 14 维特征全量返回
    assert data["features"]["f3_nf"] == 3
    assert data["features"]["f6_ld"] == 46
    assert data["features"]["f4_entropy"] == pytest.approx(0.77)
    assert len(data["features"]) == 14
    # 风险因素
    assert data["top_factors"][0]["feature"] == "NF 修改文件数"
    assert data["top_factors"][0]["contribution"] == pytest.approx(0.82)


def test_commit_detail_not_found(client, session: Session) -> None:
    _seed(session)

    response = client.get("/api/v1/commits/" + "f" * 40)

    assert response.status_code == 404
    assert response.json()["code"] == "COMMIT_NOT_FOUND"


def test_commit_detail_not_ready_without_prediction(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash="a" * 40,
            committed_at=datetime(2026, 9, 18, 10, 0),
        )
    )
    session.commit()

    response = client.get("/api/v1/commits/" + "a" * 40)

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"
