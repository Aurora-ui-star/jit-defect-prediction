"""阈值变更后按新阈值重算分类指标（变更 recompute-metrics-by-threshold）。"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.offline.metrics import effort_unaware_metrics
from app.repositories import RepositoryRepo
from app.services.metric_recompute import (
    SOURCE_PREDICTIONS,
    SOURCE_TEST_SPLIT,
    recompute_threshold_metrics,
)

URL = "https://github.com/apache/activemq"

LABELS = [1, 1, 0, 0]
SCORES = [0.9, 0.4, 0.6, 0.1]


def _repository(session: Session) -> Repository:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    return repository


def _snapshot_model(session: Session, repository: Repository) -> ModelRun:
    """训练产物的形态：指标来自测试集快照。"""
    model = ModelRun(
        name="logistic-snapshot",
        model_type="logistic",
        repository_id=repository.id,
        status="DONE",
        config={
            "metrics_source": SOURCE_TEST_SPLIT,
            "evaluation_sample": {"threshold": 0.5, "labels": LABELS, "scores": SCORES},
        },
    )
    session.add(model)
    session.commit()
    return model


def test_recompute_uses_stored_test_split(session: Session) -> None:
    repository = _repository(session)
    model = _snapshot_model(session, repository)

    changed = recompute_threshold_metrics(session, repository, 0.5)

    assert changed == 1
    expected = effort_unaware_metrics(LABELS, SCORES, threshold=0.5)
    session.refresh(model)
    assert model.f1 == pytest.approx(expected.f1)
    assert model.precision == pytest.approx(expected.precision)
    assert model.recall == pytest.approx(expected.recall)
    assert model.mcc == pytest.approx(expected.mcc)
    assert model.threshold == pytest.approx(0.5)
    assert model.auc == pytest.approx(expected.auc)


def test_recompute_raises_threshold_and_drops_scores_below_it(session: Session) -> None:
    """阈值抬到 0.8 后只有 0.9 判为有缺陷：召回降到 0.5、精确率升到 1。"""
    repository = _repository(session)
    model = _snapshot_model(session, repository)

    recompute_threshold_metrics(session, repository, 0.8)

    session.refresh(model)
    assert model.threshold == pytest.approx(0.8)
    assert model.recall == pytest.approx(0.5)
    assert model.precision == pytest.approx(1.0)
    assert model.f1 == pytest.approx(2 / 3)
    # AUC 只看排序，不随阈值变化
    assert model.auc == pytest.approx(effort_unaware_metrics(LABELS, SCORES).auc)


def test_recompute_falls_back_to_labelled_predictions(session: Session) -> None:
    """旧模型没有测试集快照时，用它在仓库里的已标注预测重算。"""
    repository = _repository(session)
    model = ModelRun(
        name="logistic-legacy",
        model_type="logistic",
        repository_id=repository.id,
        status="DONE",
        config={},
    )
    session.add(model)
    session.flush()
    pairs = [(1, 0.9), (1, 0.55), (0, 0.2)]
    for index, (label, probability) in enumerate(pairs, start=1):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040d}",
            author="dev",
            committed_at=datetime(2026, 1, index),
            is_defect_introducing=bool(label),
        )
        session.add(commit)
        session.flush()
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=probability,
                risk_level="HIGH" if probability >= 0.5 else "LOW",
            )
        )
    session.commit()

    recompute_threshold_metrics(session, repository, 0.6)

    session.refresh(model)
    assert model.config["metrics_source"] == SOURCE_PREDICTIONS
    assert model.threshold == pytest.approx(0.6)
    # 0.6 阈值下只有 0.9 命中，而真实正例有两条（0.9 与 0.55）→ 召回 0.5
    assert model.recall == pytest.approx(0.5)
    assert model.precision == pytest.approx(1.0)


def test_recompute_skips_models_without_any_labels(session: Session) -> None:
    repository = _repository(session)
    model = ModelRun(
        name="logistic-empty",
        model_type="logistic",
        repository_id=repository.id,
        status="DONE",
        config={},
    )
    session.add(model)
    session.commit()

    assert recompute_threshold_metrics(session, repository, 0.5) == 0
    session.refresh(model)
    assert model.threshold is None
    assert model.f1 is None


def test_recompute_ignores_models_of_other_repositories(session: Session) -> None:
    repository = _repository(session)
    other = RepositoryRepo(session).upsert("https://github.com/apache/kafka")
    session.commit()
    model = ModelRun(
        name="logistic-other",
        model_type="logistic",
        repository_id=other.id,
        status="DONE",
        config={
            "metrics_source": SOURCE_TEST_SPLIT,
            "evaluation_sample": {"threshold": 0.5, "labels": LABELS, "scores": SCORES},
        },
    )
    session.add(model)
    session.commit()

    assert recompute_threshold_metrics(session, repository, 0.5) == 0
    session.refresh(model)
    assert model.threshold is None


def test_update_threshold_endpoint_reports_recomputed_models(client, session: Session) -> None:
    repository = _repository(session)
    _snapshot_model(session, repository)

    data = client.put(
        f"/api/v1/repositories/{repository.id}/threshold", json={"threshold": 0.7}
    ).json()["data"]

    assert data["metrics_recomputed"] == 1
