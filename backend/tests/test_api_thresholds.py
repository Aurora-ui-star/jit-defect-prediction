"""仓库级缺陷阈值接口测试（变更 switch-to-binary-defect-threshold）。

判定口径：`P(缺陷) >= 阈值` 判为有缺陷（HIGH），否则为无缺陷（LOW）。
"""

from __future__ import annotations

from datetime import datetime

import pytest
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
        risk_level="HIGH",
    )
    session.add(prediction)
    session.commit()
    return repository, commit, prediction


def test_repository_payload_exposes_threshold(client, session: Session) -> None:
    """未配置仓库阈值时回落到全局默认 0.5，接口直接把它透出给前端。"""
    repository, _, _ = _seed(session)

    data = client.get(f"/api/v1/repositories/{repository.id}").json()["data"]

    assert data["threshold"] == pytest.approx(0.5)


def test_update_threshold_regrades_existing_predictions(client, session: Session) -> None:
    repository, _, prediction = _seed(session)

    data = client.put(
        f"/api/v1/repositories/{repository.id}/threshold",
        json={"threshold": 0.7},
    ).json()["data"]

    assert data["regraded"] == 1
    assert data["threshold"] == pytest.approx(0.7)
    session.expire_all()
    # 0.6 < 0.7 → 由「有缺陷」翻转为「无缺陷」
    assert session.get(Prediction, prediction.id).risk_level == "LOW"


def test_update_threshold_regrades_to_defect(client, session: Session) -> None:
    """阈值下调后，原本判为无缺陷的提交必须变成有缺陷——重分级两个方向都要对。"""
    repository, _, prediction = _seed(session)
    session.get(Prediction, prediction.id).risk_level = "LOW"
    session.commit()

    client.put(f"/api/v1/repositories/{repository.id}/threshold", json={"threshold": 0.4})

    session.expire_all()
    assert session.get(Prediction, prediction.id).risk_level == "HIGH"


@pytest.mark.parametrize("bad_threshold", [0, 1, -0.1, 1.5])
def test_update_threshold_rejects_out_of_range(
    client, session: Session, bad_threshold: float
) -> None:
    repository, _, _ = _seed(session)

    response = client.put(
        f"/api/v1/repositories/{repository.id}/threshold",
        json={"threshold": bad_threshold},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "THRESHOLD_INVALID"


def test_update_threshold_unknown_repository(client) -> None:
    response = client.put("/api/v1/repositories/9999/threshold", json={"threshold": 0.5})

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_persist_predictions_uses_given_threshold(session: Session) -> None:
    repository, commit, _ = _seed(session)
    model = ModelRun(name="logistic-repo", model_type="logistic", repository_id=repository.id)
    session.add(model)
    session.flush()

    persist_predictions(session, model, [(commit.id, 0.55)], threshold=0.5)

    prediction = (
        session.query(Prediction).filter_by(model_run_id=model.id, commit_id=commit.id).one()
    )
    assert prediction.risk_level == "HIGH"


def test_persist_predictions_boundary_is_defect(session: Session) -> None:
    """恰好等于阈值算有缺陷：0.5 是老师的判定口径，边界不能含糊。"""
    repository, commit, _ = _seed(session)
    model = ModelRun(name="logistic-edge", model_type="logistic", repository_id=repository.id)
    session.add(model)
    session.flush()

    persist_predictions(session, model, [(commit.id, 0.5)], threshold=0.5)

    prediction = (
        session.query(Prediction).filter_by(model_run_id=model.id, commit_id=commit.id).one()
    )
    assert prediction.risk_level == "HIGH"


def test_threshold_for_falls_back_to_global_settings(session: Session) -> None:
    from app.core.config import get_settings
    from app.services.thresholds import threshold_for

    settings = get_settings()
    repository = RepositoryRepo(session).upsert("https://github.com/a/fallback")
    session.commit()

    assert threshold_for(repository) == pytest.approx(float(settings.defect_threshold))


def test_threshold_for_prefers_repository_override(session: Session) -> None:
    from app.services.thresholds import threshold_for

    repository = RepositoryRepo(session).upsert("https://github.com/a/override")
    repository.defect_threshold = 0.6
    session.commit()

    assert threshold_for(repository) == pytest.approx(0.6)


def test_save_threshold_without_repository_and_inherit(client, session: Session) -> None:
    """U27：无仓库账号也能保存阈值（落 user_setting），新建首个仓库时继承。"""
    data = client.put("/api/v1/me/threshold", json={"threshold": 0.7}).json()["data"]

    assert data["threshold"] == pytest.approx(0.7)
    assert data["repositories"] == 0
    assert data["regraded"] == 0

    from app.models.user_setting import UserSetting

    row = session.query(UserSetting).filter_by(key="defect_threshold").one()
    assert row.value == "0.7"

    created = client.post(
        "/api/v1/repositories", json={"url": "https://github.com/apache/activemq"}
    )
    assert created.status_code == 201
    assert created.json()["data"]["threshold"] == pytest.approx(0.7)


@pytest.mark.parametrize("bad_threshold", [0, 1, -0.2, 2])
def test_account_threshold_rejects_out_of_range(client, bad_threshold: float) -> None:
    response = client.put("/api/v1/me/threshold", json={"threshold": bad_threshold})

    assert response.status_code == 400
    assert response.json()["code"] == "THRESHOLD_INVALID"


def test_account_threshold_syncs_existing_repositories(client, session: Session) -> None:
    """账号已有仓库时，账号级入口与仓库入口同效：写入全部仓库并重算存量预测。"""
    repository, _, prediction = _seed(session)

    data = client.put("/api/v1/me/threshold", json={"threshold": 0.7}).json()["data"]

    assert data["repositories"] == 1
    assert data["regraded"] == 1
    session.expire_all()
    assert session.get(Repository, repository.id).defect_threshold == pytest.approx(0.7)
    assert session.get(Prediction, prediction.id).risk_level == "LOW"
