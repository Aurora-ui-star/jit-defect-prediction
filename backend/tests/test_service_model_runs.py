"""最优模型登记与生效测试（任务 5.5）。

覆盖规格的三个场景：尚无生效模型、新模型优于当前生效、新模型不优于当前生效；
另覆盖「本批缺少 AUC」与「AUC 并列」两种边界。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.repositories import ModelRunRepo
from app.services import register_best_model


def _model(session: Session, *, name: str, auc: float | None, active: bool = False) -> ModelRun:
    """造一条模型记录；AUC 可为空，用于覆盖「无法比较」的分支。"""
    model = ModelRun(
        name=name,
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=auc,
        is_active=active,
    )
    session.add(model)
    session.flush()
    return model


def test_activates_best_model_when_none_is_active(session: Session) -> None:
    """尚无生效模型 → 取本批 AUC 最高的登记为生效。"""
    low = _model(session, name="low", auc=0.70)
    high = _model(session, name="high", auc=0.85)
    middle = _model(session, name="middle", auc=0.78)

    outcome = register_best_model(session, [low, high, middle])

    assert outcome.changed is True
    assert outcome.previous is None
    assert outcome.activated is high
    assert high.is_active is True
    assert low.is_active is False
    assert middle.is_active is False
    assert ModelRunRepo(session).get_active() is high


def test_replaces_active_model_when_new_model_is_better(session: Session) -> None:
    """新模型 AUC 更高 → 新模型生效，原生效模型置为非生效。"""
    current = _model(session, name="current", auc=0.80, active=True)
    better = _model(session, name="better", auc=0.90)

    outcome = register_best_model(session, [better])

    assert outcome.changed is True
    assert outcome.previous is current
    assert outcome.activated is better
    assert better.is_active is True
    assert current.is_active is False
    assert ModelRunRepo(session).get_active() is better


def test_keeps_active_model_when_new_model_is_not_better(session: Session) -> None:
    """新模型 AUC 不高于当前生效 → 保持原生效，本批记录仍留在库中。"""
    current = _model(session, name="current", auc=0.90, active=True)
    worse = _model(session, name="worse", auc=0.85)
    tie = _model(session, name="tie", auc=0.90)

    outcome = register_best_model(session, [worse, tie])

    assert outcome.changed is False
    assert outcome.previous is None
    assert outcome.activated is current
    assert current.is_active is True
    assert worse.is_active is False
    assert tie.is_active is False
    # 未替换不等于不记录：两批记录都还在
    assert len(ModelRunRepo(session).list_by_auc()) == 3


def test_batch_without_auc_changes_nothing(session: Session) -> None:
    """本批没有任何 AUC 时无法比较，保持现状。"""
    current = _model(session, name="current", auc=0.80, active=True)
    unknown = _model(session, name="unknown", auc=None)

    outcome = register_best_model(session, [unknown])

    assert outcome.changed is False
    assert outcome.activated is current
    assert unknown.is_active is False


def test_ties_are_broken_by_lowest_id_for_determinism(session: Session) -> None:
    """AUC 并列时取 id 较小者，结果不随传入顺序变化。"""
    first = _model(session, name="first", auc=0.8)
    second = _model(session, name="second", auc=0.8)

    outcome = register_best_model(session, [second, first])

    assert outcome.activated is first
    assert first.is_active is True
    assert second.is_active is False
