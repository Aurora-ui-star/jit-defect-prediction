"""评估指标按风险阈值重算（C8）。

验收口径：「把阈值从 0.7 调到 0.5，评估页的 F1 / Precision / Recall 跟着变」。
这里用同一份测试集打分、两个仓库阈值直接对比，避免依赖 FastAPI 请求。
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.services.model_metrics import metrics_for_run, threshold_for_run

LABELS = [1, 1, 0, 0, 0]
"""三负两正；0.55 的负例让 Precision 随阈值变化。"""

SCORES = [0.9, 0.6, 0.55, 0.2, 0.1]


def _repository(session: Session, *, high: float | None) -> Repository:
    repository = Repository(url=f"https://example.test/threshold-{high}", defect_threshold=high)
    session.add(repository)
    session.commit()
    return repository


def _run(
    session: Session,
    repository: Repository | None = None,
    *,
    test_scores: dict | None = None,
    f1: float | None = None,
    precision: float | None = None,
    mcc: float | None = None,
    evaluated_at: datetime | None = datetime(2026, 1, 1),
    owner_id: int | None = None,
) -> ModelRun:
    run = ModelRun(
        name="logistic-test",
        model_type="logistic",
        feature_set="kamei14",
        repository_id=repository.id if repository else None,
        owner_id=owner_id,
        test_scores=test_scores,
        f1=f1,
        precision=precision,
        mcc=mcc,
        evaluated_at=evaluated_at,
    )
    session.add(run)
    session.commit()
    return run


def test_metrics_follow_repository_threshold(session: Session) -> None:
    """同一份打分，仓库阈值 0.7 与 0.5 得到不同的 F1 / Precision / Recall。"""
    strict = _run(
        session,
        _repository(session, high=0.7),
        test_scores={"labels": LABELS, "scores": SCORES},
    )
    loose = _run(
        session,
        _repository(session, high=0.5),
        test_scores={"labels": LABELS, "scores": SCORES},
    )

    at_07 = metrics_for_run(session, strict)
    at_05 = metrics_for_run(session, loose)

    # 0.7：只预测 [0.9] 为正 → tp=1, fp=0, fn=1
    assert at_07["precision"] == pytest.approx(1.0)
    assert at_07["recall"] == pytest.approx(0.5)
    assert at_07["f1"] == pytest.approx(2 * 1.0 * 0.5 / 1.5)
    assert at_07["threshold"] == pytest.approx(0.7)

    # 0.5：预测 [0.9, 0.6, 0.55] 为正 → tp=2, fp=1, fn=0
    assert at_05["precision"] == pytest.approx(2 / 3)
    assert at_05["recall"] == pytest.approx(1.0)
    assert at_05["f1"] == pytest.approx(0.8)
    assert at_05["threshold"] == pytest.approx(0.5)


def test_threshold_change_is_visible_without_retraining(session: Session) -> None:
    """改仓库阈值后重新读取即可看到新指标（读时重算，无需重训）。"""
    repository = _repository(session, high=0.7)
    run = _run(session, repository, test_scores={"labels": LABELS, "scores": SCORES})
    before = metrics_for_run(session, run)

    repository.defect_threshold = 0.5
    session.commit()

    after = metrics_for_run(session, session.get(ModelRun, run.id))

    assert after["f1"] > before["f1"]
    assert after["threshold"] == pytest.approx(0.5)


def test_global_model_uses_default_threshold(session: Session) -> None:
    """全局模型（repository_id 为空）在账号没有任何仓库阈值时使用默认 0.5。"""
    run = _run(session, None, test_scores={"labels": LABELS, "scores": SCORES})

    assert threshold_for_run(session, run) == pytest.approx(0.5)
    assert metrics_for_run(session, run)["threshold"] == pytest.approx(0.5)


def test_global_model_uses_account_threshold(session: Session) -> None:
    """全局模型没有所属仓库，阈值取所属账号保存的阈值，而不是永远 0.5。"""
    owner_id = 7
    repository = Repository(
        url="https://example.test/account-threshold",
        owner_id=owner_id,
        defect_threshold=0.65,
    )
    session.add(repository)
    session.commit()
    run = _run(
        session,
        None,
        test_scores={"labels": LABELS, "scores": SCORES},
        owner_id=owner_id,
    )

    assert threshold_for_run(session, run) == pytest.approx(0.65)
    assert metrics_for_run(session, run)["threshold"] == pytest.approx(0.65)


def test_unevaluated_run_reports_null_metrics(session: Session) -> None:
    """未评估的模型不算指标：即使留存了测试集打分也返回全空。"""
    run = _run(
        session,
        _repository(session, high=0.5),
        test_scores={"labels": LABELS, "scores": SCORES},
        evaluated_at=None,
    )

    assert metrics_for_run(session, run) == {
        "f1": None,
        "precision": None,
        "recall": None,
        "mcc": None,
        "threshold": None,
    }


def test_legacy_run_without_scores_falls_back_to_stored_values(session: Session) -> None:
    """已评估的历史记录没有测试集打分：返回存值，`recall` / `threshold` 为 None。"""
    run = _run(session, _repository(session, high=0.5), f1=0.61, precision=0.55, mcc=0.44)

    metrics = metrics_for_run(session, run)

    assert metrics == {
        "f1": 0.61,
        "precision": 0.55,
        "recall": None,
        "mcc": 0.44,
        "threshold": None,
    }


def test_malformed_scores_fall_back_instead_of_crashing(session: Session) -> None:
    """标签与打分长度不一致时按历史记录处理，不抛异常。"""
    run = _run(
        session,
        _repository(session, high=0.5),
        test_scores={"labels": [1, 0], "scores": [0.9]},
        f1=0.4,
        precision=0.3,
    )

    assert metrics_for_run(session, run)["f1"] == 0.4
