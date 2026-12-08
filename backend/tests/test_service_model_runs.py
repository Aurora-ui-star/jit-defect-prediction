"""最优模型登记与生效测试（任务 5.5）。

覆盖规格的三个场景：尚无生效模型、新模型优于当前生效、新模型不优于当前生效；
另覆盖「本批缺少 AUC」与「AUC 并列」两种边界。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.repositories import ModelRunRepo
from app.services import register_best_model, register_default_model


def _model(
    session: Session,
    *,
    name: str,
    auc: float | None,
    popt: float | None = None,
    active: bool = False,
) -> ModelRun:
    """造一条模型记录；AUC / Popt 可为空，用于覆盖「无法比较」的分支。"""
    model = ModelRun(
        name=name,
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=auc,
        popt=popt,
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


# ---- 训练时的默认模型登记 ----
# 训练刚结束还没有指标，比不出「最优」；但也不能让仓库一条生效模型都没有，
# 否则预测页默认选中项为空、训练页也说「没有可用模型」。所以先登记一个「默认」。


def _finished(session: Session, *, name: str, status: str = "DONE") -> ModelRun:
    """造一条本批训练产出的记录；训练完 auc 为空。"""
    model = ModelRun(
        name=name,
        model_type="logistic",
        feature_set=FeatureSet.KAMEI14.value,
        auc=None,
        status=status,
    )
    session.add(model)
    session.flush()
    return model


def test_register_default_picks_first_completed_model(session: Session) -> None:
    """没有生效模型时，给本批挑一个默认的，让模型训完就能用。"""
    first = _finished(session, name="first")
    second = _finished(session, name="second")

    outcome = register_default_model(session, [second, first])

    assert outcome.changed is True
    # 取 id 最小的一条，与传入顺序无关：同一批并行训出来，先后没有优劣
    assert outcome.activated is first
    assert first.is_active is True
    assert second.is_active is False


def test_register_default_does_not_override_existing_active(session: Session) -> None:
    """用户已经在用的生效模型不能被悄悄换掉。

    每训一次就改默认，用户刚在预测页选好的模型会变，属于最难排查的那类问题。
    """
    active = _model(session, name="active", auc=0.80, active=True)
    fresh = _finished(session, name="fresh")

    outcome = register_default_model(session, [fresh])

    assert outcome.changed is False
    assert outcome.activated is active
    assert active.is_active is True
    assert fresh.is_active is False


def test_register_default_skips_failed_models(session: Session) -> None:
    """失败的训练不该成为默认模型——它没有可用产物。"""
    failed = _finished(session, name="failed", status="FAILED")
    ok = _finished(session, name="ok")

    outcome = register_default_model(session, [failed, ok])

    assert outcome.activated is ok
    assert failed.is_active is False


def test_register_best_replaces_default_after_evaluation(session: Session) -> None:
    """评估后有 AUC 了，按最优替换掉训练时先登记的那个默认。

    这是「默认」与「最优」的衔接点：默认那条没有指标，因此一定让位于
    真正算出 AUC 的最优项。
    """
    default_one = _finished(session, name="default")
    register_default_model(session, [default_one])
    assert default_one.is_active is True

    # 评估后两条都有 AUC，另一条更优
    default_one.auc = 0.75
    better = _model(session, name="better", auc=0.88)
    session.flush()

    outcome = register_best_model(session, [default_one, better])

    assert outcome.activated is better
    assert better.is_active is True
    assert default_one.is_active is False
def test_selects_by_popt_when_requested(session: Session) -> None:
    """按 Popt 选优时，AUC 较低但 Popt 更高的模型应生效。"""
    high_auc = _model(session, name="high-auc", auc=0.90, popt=0.40)
    high_popt = _model(session, name="high-popt", auc=0.72, popt=0.78)

    outcome = register_best_model(session, [high_auc, high_popt], metric="popt")

    assert outcome.activated is high_popt
    assert high_popt.is_active is True
    assert high_auc.is_active is False


def test_default_metric_still_uses_auc(session: Session) -> None:
    """不传口径时保持既有行为：按 AUC 选优。"""
    high_auc = _model(session, name="high-auc", auc=0.90, popt=0.40)
    high_popt = _model(session, name="high-popt", auc=0.72, popt=0.78)

    outcome = register_best_model(session, [high_auc, high_popt])

    assert outcome.activated is high_auc


def test_popt_selection_falls_back_to_auc_when_popt_missing(session: Session) -> None:
    """本批都没有 Popt（历史记录）时回落到 AUC，不把无法比较的模型推上去。"""
    first = _model(session, name="first", auc=0.80)
    second = _model(session, name="second", auc=0.86)

    outcome = register_best_model(session, [first, second], metric="popt")

    assert outcome.activated is second
