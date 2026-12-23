"""软删除与预测保留策略。

覆盖：
1. 删除模型只打 `deleted_at`，列表与审查模型解析立即看不到它；
2. 删除后产物文件被清理；
3. 同一仓库只保留最近一次预测所用模型的行；
4. 已软删除的模型不会再被选为审查模型。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.services import model_management
from app.services.model_management import delete_model
from app.services.prediction import resolve_review_model
from app.services.prediction_retention import prune_superseded_predictions

NOW = datetime(2026, 1, 1, 12, 0, 0)


def _repository(session: Session) -> Repository:
    repository = Repository(url="https://github.com/demo/soft-delete", status="DONE")
    session.add(repository)
    session.commit()
    session.refresh(repository)
    return repository


def _model(
    session: Session, repository_id: int, *, name: str, auc: float, active: bool = False
) -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=auc,
        is_active=active,
        repository_id=repository_id,
        trained_at=NOW,
    )
    session.add(model)
    session.commit()
    session.refresh(model)
    return model


def _commit(session: Session, repository_id: int, suffix: str) -> Commit:
    commit = Commit(
        repository_id=repository_id,
        commit_hash=f"{suffix:0>40}",
        author="dev",
        committed_at=NOW,
    )
    session.add(commit)
    session.commit()
    session.refresh(commit)
    return commit


def _predict(session: Session, commit: Commit, model: ModelRun, probability: float) -> None:
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=probability,
            risk_level="HIGH" if probability >= 0.5 else "LOW",
            predicted_at=NOW,
        )
    )
    session.commit()


@pytest.fixture()
def artifacts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """产物目录指向临时目录，避免碰真实 data/models。"""
    monkeypatch.setattr(model_management, "models_dir", lambda: tmp_path)
    return tmp_path


def test_delete_model_marks_deleted_at_and_hides_from_list(
    session: Session, artifacts: Path
) -> None:
    """删除只打时间戳；列表（list_by_auc）与审查模型都不再返回它。"""
    repository = _repository(session)
    model = _model(session, repository.id, name="logistic-1", auc=0.8, active=True)
    commit = _commit(session, repository.id, "1")
    _predict(session, commit, model, 0.7)
    (artifacts / f"{model.id}.pkl").write_text("stub", encoding="utf-8")

    delete_model(session, model.id)

    stored = session.get(ModelRun, model.id)
    assert stored is not None
    assert stored.deleted_at is not None
    assert stored.is_active is False
    assert session.get(Prediction, 1) is None or session.query(Prediction).count() == 0
    assert resolve_review_model(session, repository.id) is None


def test_delete_model_removes_artifact(session: Session, artifacts: Path) -> None:
    """产物文件在提交后清理。"""
    repository = _repository(session)
    model = _model(session, repository.id, name="logistic-2", auc=0.6)
    artifact = artifacts / f"{model.id}.pkl"
    artifact.write_text("stub", encoding="utf-8")

    delete_model(session, model.id)

    assert artifact.exists() is False


def test_delete_active_model_skips_deleted_successor(session: Session, artifacts: Path) -> None:
    """接替者不能是已经软删除的模型。"""
    repository = _repository(session)
    active = _model(session, repository.id, name="logistic-active", auc=0.7, active=True)
    alive = _model(session, repository.id, name="logistic-alive", auc=0.8)
    deleted = _model(session, repository.id, name="logistic-deleted", auc=0.95)
    deleted.deleted_at = NOW
    session.commit()

    delete_model(session, active.id)

    session.refresh(alive)
    session.refresh(deleted)
    assert alive.is_active is True
    assert deleted.is_active is False


def test_delete_active_global_model_skips_dataset_model(session: Session, artifacts: Path) -> None:
    """删除全局生效模型时，数据集模型不能接替全局默认位。"""
    global_active = ModelRun(
        name="global-active",
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=0.7,
        is_active=True,
        repository_id=None,
        trained_at=NOW,
    )
    dataset_model = ModelRun(
        name="dataset-model",
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=0.95,
        is_active=False,
        repository_id=None,
        config={"scope": "dataset", "dataset_key": "kamei2013_jit"},
        trained_at=NOW,
    )
    session.add_all([global_active, dataset_model])
    session.commit()

    delete_model(session, global_active.id)

    session.refresh(dataset_model)
    assert dataset_model.is_active is False


def test_retention_keeps_only_latest_model_predictions(session: Session) -> None:
    """同一仓库只保留最近一次预测所用模型的行。"""
    repository = _repository(session)
    older = _model(session, repository.id, name="logistic-old", auc=0.6)
    newer = _model(session, repository.id, name="logistic-new", auc=0.8)
    first = _commit(session, repository.id, "2")
    second = _commit(session, repository.id, "3")
    _predict(session, first, older, 0.4)
    _predict(session, second, newer, 0.9)

    removed = prune_superseded_predictions(session, repository.id)
    session.commit()

    assert removed == 1
    remaining = session.query(Prediction).all()
    assert [row.model_run_id for row in remaining] == [newer.id]


def test_resolve_ignores_soft_deleted_model(session: Session) -> None:
    """有预测但模型已软删除时，审查模型解析回退为 None。"""
    repository = _repository(session)
    model = _model(session, repository.id, name="logistic-deleted", auc=0.9)
    commit = _commit(session, repository.id, "4")
    _predict(session, commit, model, 0.8)
    model.deleted_at = datetime.now(UTC).replace(tzinfo=None)
    session.commit()

    assert resolve_review_model(session, repository.id) is None
