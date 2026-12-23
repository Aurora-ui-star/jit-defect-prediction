"""模型保留策略测试：每个（作用域 + 算法 + 特征集）只保留三份。"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.services import model_cleanup
from app.services.model_cleanup import prune_models


def _model(
    session: Session,
    *,
    name: str,
    auc: float | None,
    trained_at: datetime,
    batch_id: str | None = None,
    active: bool = False,
    repository_id: int | None = None,
    owner_id: int | None = None,
) -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=auc,
        is_active=active,
        batch_id=batch_id,
        trained_at=trained_at,
        repository_id=repository_id,
        owner_id=owner_id,
    )
    session.add(model)
    session.flush()
    return model


@pytest.fixture()
def models_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """把模型产物目录指向临时目录，避免碰真实 data/models。"""
    monkeypatch.setattr(model_cleanup, "models_dir", lambda: tmp_path)
    return tmp_path


def _artifact(directory: Path, model: ModelRun) -> Path:
    path = directory / f"{model.id}.pkl"
    path.write_bytes(b"stub")
    return path


def test_prune_keeps_active_latest_and_best(session: Session, models_dir: Path) -> None:
    """默认模型、最近一批最优与历史最优留下，其余连产物一起删。"""
    base = datetime(2026, 11, 1, 8, 0, 0)
    active = _model(session, name="active", auc=0.70, trained_at=base, batch_id="b1", active=True)
    latest_best = _model(
        session, name="latest", auc=0.75, trained_at=base + timedelta(hours=2), batch_id="b2"
    )
    history_best = _model(
        session, name="best", auc=0.90, trained_at=base - timedelta(hours=2), batch_id="b0"
    )
    low = _model(session, name="low", auc=0.60, trained_at=base - timedelta(hours=2), batch_id="b0")
    lower = _model(
        session, name="lower", auc=0.55, trained_at=base + timedelta(hours=1), batch_id="b1"
    )

    artifacts = {
        model.id: _artifact(models_dir, model)
        for model in (active, latest_best, history_best, low, lower)
    }

    removed = prune_models(session)

    assert removed == 2
    kept = {model.name for model in session.query(ModelRun).filter(ModelRun.deleted_at.is_(None))}
    assert kept == {"active", "latest", "best"}
    assert artifacts[low.id].exists() is False
    assert artifacts[lower.id].exists() is False
    assert artifacts[history_best.id].exists() is True


def test_prune_does_not_mix_owners_in_same_group(session: Session, models_dir: Path) -> None:
    """同组模型按账号分开保留：账号 A 的模型再多也不能清掉账号 B 的模型。"""
    base = datetime(2026, 11, 1, 8, 0, 0)
    for index in range(4):
        _model(
            session,
            name=f"owner1-{index}",
            auc=0.6 + index * 0.05,
            trained_at=base + timedelta(hours=index),
            batch_id=f"b{index}",
            owner_id=1,
        )
    other = _model(session, name="owner2", auc=0.7, trained_at=base, batch_id="b0", owner_id=2)

    removed = prune_models(session)

    assert removed == 3
    kept = session.get(ModelRun, other.id)
    assert kept is not None and kept.deleted_at is None


def test_prune_leaves_small_groups_alone(session: Session, models_dir: Path) -> None:
    """分组内不足三份时不动任何模型。"""
    base = datetime(2026, 11, 1, 8, 0, 0)
    _model(session, name="a", auc=0.7, trained_at=base, batch_id="b1", active=True)
    _model(session, name="b", auc=0.8, trained_at=base, batch_id="b1")

    assert prune_models(session) == 0
    assert session.query(ModelRun).count() == 2


def test_prune_without_batch_keeps_active_and_best(session: Session, models_dir: Path) -> None:
    """没有批次信息时，只保默认模型与历史最优。"""
    base = datetime(2026, 11, 1, 8, 0, 0)
    active = _model(session, name="active", auc=0.60, trained_at=base, active=True)
    best = _model(session, name="best", auc=0.85, trained_at=base)
    worse_one = _model(session, name="worse-1", auc=0.50, trained_at=base)
    worse_two = _model(session, name="worse-2", auc=0.40, trained_at=base)

    assert prune_models(session) == 2
    kept = {model.name for model in session.query(ModelRun).filter(ModelRun.deleted_at.is_(None))}
    assert kept == {active.name, best.name}
    assert worse_one.id is not None and worse_two.id is not None
