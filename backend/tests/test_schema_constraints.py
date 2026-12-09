"""数据层行为测试：唯一约束、级联关系、风险等级映射、特征顺序。

约束要求见《产品设计文档》「3. 数据库表的设计」。
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Commit,
    Dataset,
    FeatureSet,
    FeatureVector,
    ModelRun,
    Prediction,
    Repository,
    RiskLevel,
    TaskStatus,
)
from app.models.prediction import classify_risk

COMMITTED_AT = datetime(2026, 9, 18, 10, 24)
HASH_A = "a" * 40
HASH_B = "b" * 40


def _make_repository(
    session: Session, url: str = "https://github.com/apache/activemq"
) -> Repository:
    repo = Repository(url=url, max_commits=2000, status=TaskStatus.QUEUED.value)
    session.add(repo)
    session.commit()
    return repo


def _make_commit(session: Session, repo: Repository, commit_hash: str = HASH_A) -> Commit:
    commit = Commit(repository_id=repo.id, commit_hash=commit_hash, committed_at=COMMITTED_AT)
    session.add(commit)
    session.commit()
    return commit


def test_core_tables_registered(engine) -> None:
    """六张业务表 + user / user_setting + cleaning_run。"""
    from app.db.base import Base

    assert set(Base.metadata.tables) == {
        "repository",
        "commit",
        "feature_vector",
        "model_run",
        "prediction",
        "dataset",
        "user",
        "user_setting",
        "cleaning_run",
        "dataset_sample",
        "training_epoch",
        "audit_log",
        "training_job",
    }


def test_dataset_key_must_be_unique_per_owner(session: Session) -> None:
    """同一账号重复登记同一个 key 会冲突，不同账号可以各登记一份。"""
    session.add(Dataset(dataset_key="upload-shared", name="第一份", owner_id=1))
    session.commit()

    session.add(Dataset(dataset_key="upload-shared", name="重复登记", owner_id=1))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Dataset(dataset_key="upload-shared", name="另一个账号", owner_id=2))
    session.commit()
    assert session.query(Dataset).filter_by(dataset_key="upload-shared").count() == 2


def test_feature_set_defaults_to_kamei14(session: Session) -> None:
    commit = _make_commit(session, _make_repository(session))
    fv = FeatureVector(commit_id=commit.id)
    session.add(fv)
    session.commit()

    assert fv.feature_set == FeatureSet.KAMEI14.value


def test_semantic_vector_is_optional_but_storable(session: Session) -> None:
    commit = _make_commit(session, _make_repository(session))
    fv = FeatureVector(
        commit_id=commit.id,
        feature_set=FeatureSet.KAMEI14_SEMANTIC.value,
        semantic_vector=[0.1, 0.2, 0.3],
    )
    session.add(fv)
    session.commit()
    session.refresh(fv)

    assert fv.semantic_vector == [0.1, 0.2, 0.3]


def test_defect_type_is_optional(session: Session) -> None:
    commit = _make_commit(session, _make_repository(session))

    assert commit.defect_type is None
    commit.defect_type = "逻辑错误"
    session.commit()
    session.refresh(commit)
    assert commit.defect_type == "逻辑错误"


def test_repository_url_must_be_unique_per_owner(session: Session) -> None:
    """同一账号重复接入同一地址冲突，不同账号各自一份。"""
    session.add(
        Repository(
            url="https://github.com/apache/activemq",
            max_commits=2000,
            status=TaskStatus.QUEUED.value,
            owner_id=1,
        )
    )
    session.commit()
    session.add(Repository(url="https://github.com/apache/activemq", max_commits=500, owner_id=1))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Repository(url="https://github.com/apache/activemq", max_commits=500, owner_id=2))
    session.commit()
    assert (
        session.query(Repository).filter_by(url="https://github.com/apache/activemq").count() == 2
    )


def test_commit_hash_unique_within_repository(session: Session) -> None:
    repo = _make_repository(session)
    _make_commit(session, repo, HASH_A)

    session.add(Commit(repository_id=repo.id, commit_hash=HASH_A, committed_at=COMMITTED_AT))
    with pytest.raises(IntegrityError):
        session.commit()


def test_same_hash_allowed_across_repositories(session: Session) -> None:
    repo_a = _make_repository(session)
    repo_b = _make_repository(session, "https://github.com/apache/lucene")
    _make_commit(session, repo_a, HASH_A)
    _make_commit(session, repo_b, HASH_A)

    assert session.query(Commit).count() == 2


def test_feature_vector_is_one_to_one(session: Session) -> None:
    commit = _make_commit(session, _make_repository(session))
    session.add(FeatureVector(commit_id=commit.id))
    session.commit()

    session.add(FeatureVector(commit_id=commit.id))
    with pytest.raises(IntegrityError):
        session.commit()


def test_prediction_unique_per_commit_and_model(session: Session) -> None:
    commit = _make_commit(session, _make_repository(session))
    model = ModelRun(name="rf-v1", model_type="random_forest", is_active=True)
    session.add(model)
    session.commit()

    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.92,
            risk_level=RiskLevel.HIGH.value,
        )
    )
    session.commit()

    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.5,
            risk_level=RiskLevel.MEDIUM.value,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_feature_vector_array_order_is_fixed(session: Session) -> None:
    commit = _make_commit(session, _make_repository(session))
    fv = FeatureVector(commit_id=commit.id, f1_ns=1, f3_nf=3, f5_la=128, f14_nuc=9)
    session.add(fv)
    session.commit()

    values = fv.to_array()
    assert len(values) == 14
    assert values[0] == 1.0  # f1_ns
    assert values[2] == 3.0  # f3_nf
    assert values[4] == 128.0  # f5_la
    assert values[13] == 9.0  # f14_nuc


@pytest.mark.parametrize(
    ("probability", "expected"),
    [
        (0.92, RiskLevel.HIGH),
        (0.50, RiskLevel.HIGH),  # 阈值边界算有缺陷
        (0.49, RiskLevel.LOW),
        (0.00, RiskLevel.LOW),
    ],
)
def test_classify_risk_boundaries(probability: float, expected: RiskLevel) -> None:
    assert classify_risk(probability) is expected


@pytest.mark.parametrize(
    ("probability", "threshold", "expected"),
    [
        (0.55, 0.5, RiskLevel.HIGH),
        (0.55, 0.6, RiskLevel.LOW),
        (0.72, 0.7, RiskLevel.HIGH),
        (0.69, 0.6, RiskLevel.HIGH),
    ],
)
def test_classify_risk_honours_custom_threshold(
    probability: float, threshold: float, expected: RiskLevel
) -> None:
    assert classify_risk(probability, threshold) is expected
