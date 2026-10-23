"""风险预测服务层测试（任务 7.3 / 7.4）：排序、筛选、未就绪、提交详情。

与接口测试互补，直接验证服务层与仓储查询的行为。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.repositories import RepositoryRepo
from app.services.prediction import (
    SORT_RISK_DESC,
    SORT_TIME_DESC,
    get_commit_detail,
    list_risk_predictions,
)

URL = "https://github.com/apache/lucene"


def _seed(session: Session, probabilities: list[float], *, active: bool = True):
    repository = RepositoryRepo(session).upsert(URL)
    model = ModelRun(
        name="xgb",
        model_type="xgboost",
        feature_set=FeatureSet.KAMEI14.value,
        is_active=active,
    )
    session.add(model)
    session.flush()

    base = datetime(2026, 9, 1, 12, 0)
    for index, probability in enumerate(probabilities):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index + 1:040x}",
            author="dev",
            committed_at=base + timedelta(hours=index),
        )
        session.add(commit)
        session.flush()
        session.add(FeatureVector(commit_id=commit.id, f3_nf=index + 1, feature_set="kamei14"))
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
            )
        )
    session.commit()
    return repository, model


def test_page_orders_by_risk_desc(session: Session) -> None:
    repository, model = _seed(session, [0.2, 0.9, 0.5])

    result = list_risk_predictions(session, repository.id, sort=SORT_RISK_DESC)

    assert result.model_run_id == model.id
    assert [i.prediction.risk_probability for i in result.items] == [0.9, 0.5, 0.2]


def test_page_orders_by_time_desc(session: Session) -> None:
    repository, _ = _seed(session, [0.2, 0.9, 0.5])

    result = list_risk_predictions(session, repository.id, sort=SORT_TIME_DESC)

    times = [i.commit.committed_at for i in result.items]
    assert times == sorted(times, reverse=True)


def test_page_size_is_capped(session: Session) -> None:
    repository, _ = _seed(session, [0.1, 0.2])

    result = list_risk_predictions(session, repository.id, size=10_000)

    assert result.size <= 100


def test_filter_matches_only_requested_level(session: Session) -> None:
    repository, _ = _seed(session, [0.9, 0.5, 0.1])

    result = list_risk_predictions(session, repository.id, risk_level="HIGH")

    assert result.total == 1
    assert result.items[0].prediction.risk_level == "HIGH"


def test_filter_no_match_returns_empty_not_error(session: Session) -> None:
    # 全是 LOW，筛 HIGH 应得到空列表而非未就绪异常。
    repository, _ = _seed(session, [0.1, 0.2])

    result = list_risk_predictions(session, repository.id, risk_level="HIGH")

    assert result.total == 0
    assert result.items == []


def test_not_ready_when_no_predictions_at_all(session: Session) -> None:
    repository, _ = _seed(session, [])

    with pytest.raises(ApiError) as exc:
        list_risk_predictions(session, repository.id)

    assert exc.value.code is ErrorCode.PREDICTION_NOT_READY


def test_not_ready_when_no_active_model(session: Session) -> None:
    repository, _ = _seed(session, [0.5], active=False)

    with pytest.raises(ApiError) as exc:
        list_risk_predictions(session, repository.id)

    assert exc.value.code is ErrorCode.PREDICTION_NOT_READY


def test_page_beyond_total_is_empty(session: Session) -> None:
    repository, _ = _seed(session, [0.5, 0.6])

    result = list_risk_predictions(session, repository.id, page=3, size=20)

    assert result.items == []
    assert result.total == 2


def test_detail_returns_all_14_features(session: Session) -> None:
    repository, _ = _seed(session, [0.8])

    detail = get_commit_detail(session, f"{1:040x}")

    assert detail.prediction.risk_probability == pytest.approx(0.8)
    assert len(detail.features) == 14
    assert detail.features["f3_nf"] == 1


def test_detail_commit_not_found(session: Session) -> None:
    _seed(session, [0.8])

    with pytest.raises(ApiError) as exc:
        get_commit_detail(session, "f" * 40)

    assert exc.value.code is ErrorCode.COMMIT_NOT_FOUND


def test_only_active_model_predictions_are_returned(session: Session) -> None:
    """任务 6.5：存在多模型预测时，只返回当前生效模型产出的结果。"""
    repository, active_model = _seed(session, [0.9, 0.1], active=True)
    commits = list(session.scalars(select(Commit).where(Commit.repository_id == repository.id)))

    # 另一个模型对同一批提交也产出了预测，但它不是生效模型
    stale = ModelRun(
        name="stale",
        model_type="random_forest",
        feature_set=FeatureSet.KAMEI14.value,
        is_active=False,
    )
    session.add(stale)
    session.flush()
    session.add_all(
        [
            Prediction(
                commit_id=commit.id,
                model_run_id=stale.id,
                risk_probability=0.05,
                risk_level=RiskLevel.LOW.value,
            )
            for commit in commits
        ]
    )
    session.commit()

    page = list_risk_predictions(session, repository.id)

    assert page.model_run_id == active_model.id
    assert page.total == len(commits)
    assert all(item.prediction.model_run_id == active_model.id for item in page.items)
