"""仓储层行为测试：各实体的增删改查，以及幂等 upsert 与生效模型切换。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Commit, Dataset, FeatureVector, ModelRun, Prediction, RiskLevel
from app.repositories import (
    CommitRepo,
    DatasetRepo,
    FeatureVectorRepo,
    ModelRunRepo,
    PredictionRepo,
    RepositoryRepo,
)

COMMITTED_AT = datetime(2026, 9, 18, 10, 24)
HASH_A = "a" * 40
URL = "https://github.com/apache/activemq"
URL_B = "https://github.com/apache/lucene"


def _seed_repository(session: Session):
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    return repository


def _seed_commit(session: Session, repository_id: int) -> Commit:
    commit = CommitRepo(session).upsert(
        Commit(repository_id=repository_id, commit_hash=HASH_A, committed_at=COMMITTED_AT)
    )
    session.commit()
    return commit


def test_repository_crud(session: Session) -> None:
    repos = RepositoryRepo(session)
    created = repos.upsert(URL, max_commits=500)
    session.commit()

    assert created.id is not None
    assert repos.get(created.id) is created
    assert repos.count() == 1
    assert [r.id for r in repos.list()] == [created.id]
    assert repos.list_by_status("QUEUED") == [created]
    assert repos.list_by_status("DONE") == []

    repos.delete(created)
    session.commit()
    assert repos.count() == 0
    assert repos.get_by_url(URL) is None


def test_repository_upsert_reuses_existing_row(session: Session) -> None:
    repos = RepositoryRepo(session)
    first = repos.upsert(URL)
    session.commit()
    second = repos.upsert(URL, max_commits=999, status="RUNNING")
    session.commit()

    assert repos.count() == 1
    assert second.id == first.id
    assert second.max_commits == 999
    assert second.status == "RUNNING"


def test_repository_list_pagination(session: Session) -> None:
    repos = RepositoryRepo(session)
    for url in (URL, URL_B):
        repos.upsert(url)
    session.commit()

    assert len(repos.list(limit=1)) == 1
    assert len(repos.list(offset=1, limit=1)) == 1
    assert repos.list(offset=5) == []


def test_commit_crud_and_upsert(session: Session) -> None:
    repository = _seed_repository(session)
    commits = CommitRepo(session)

    first = commits.upsert(
        Commit(
            repository_id=repository.id,
            commit_hash=HASH_A,
            committed_at=COMMITTED_AT,
            files_changed=2,
        )
    )
    session.commit()
    second = commits.upsert(
        Commit(
            repository_id=repository.id,
            commit_hash=HASH_A,
            committed_at=COMMITTED_AT,
            files_changed=7,
        )
    )
    session.commit()

    assert commits.count() == 1
    assert second.id == first.id
    assert second.files_changed == 7
    assert commits.get_by_hash(repository.id, HASH_A) is first
    assert commits.get(first.id) is first
    assert commits.list_by_repository(repository.id) == [first]

    commits.delete(first)
    session.commit()
    assert commits.count() == 0


def test_feature_vector_crud_and_upsert(session: Session) -> None:
    repository = _seed_repository(session)
    commit = _seed_commit(session, repository.id)
    vectors = FeatureVectorRepo(session)

    first = vectors.upsert(FeatureVector(commit_id=commit.id, f1_ns=1, f14_nuc=9))
    session.commit()
    second = vectors.upsert(FeatureVector(commit_id=commit.id, f1_ns=5, f14_nuc=3))
    session.commit()

    assert vectors.count() == 1
    assert second.id == first.id
    assert second.f1_ns == 5
    assert second.f14_nuc == 3
    assert vectors.get_by_commit(commit.id) is first
    assert len(first.to_array()) == 14

    vectors.delete(first)
    session.commit()
    assert vectors.count() == 0


def test_model_run_crud_and_activation(session: Session) -> None:
    runs = ModelRunRepo(session)
    old = runs.add(ModelRun(name="rf-v1", model_type="random_forest", is_active=True, auc=0.71))
    session.commit()
    new = runs.add(ModelRun(name="rf-v2", model_type="random_forest", auc=0.83))
    session.commit()

    assert runs.get_active() is old

    runs.activate(new)
    session.commit()

    assert runs.get_active() is new
    assert old.is_active is False
    assert [m.id for m in runs.list_by_auc()] == [new.id, old.id]
    assert runs.count() == 2

    runs.delete(new)
    session.commit()
    assert runs.count() == 1


def test_prediction_crud_and_upsert(session: Session) -> None:
    repository = _seed_repository(session)
    commit = _seed_commit(session, repository.id)
    model = ModelRunRepo(session).add(ModelRun(name="rf-v1", model_type="random_forest"))
    session.commit()

    predictions = PredictionRepo(session)
    first = predictions.upsert(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.92,
            risk_level=RiskLevel.HIGH.value,
        )
    )
    session.commit()
    second = predictions.upsert(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.5,
            risk_level=RiskLevel.MEDIUM.value,
        )
    )
    session.commit()

    assert predictions.count() == 1
    assert second.id == first.id
    assert second.risk_probability == 0.5
    assert second.risk_level == RiskLevel.MEDIUM.value
    assert predictions.get_by_commit_model(commit.id, model.id) is first
    assert predictions.list_by_repository(repository.id) == [first]
    assert predictions.list_by_repository(repository.id, model_run_id=model.id) == [first]

    predictions.delete(first)
    session.commit()
    assert predictions.count() == 0


def test_prediction_ordering_is_descending(session: Session) -> None:
    repository = _seed_repository(session)
    commits = CommitRepo(session)
    model = ModelRunRepo(session).add(ModelRun(name="rf-v1", model_type="random_forest"))
    session.commit()

    predictions = PredictionRepo(session)
    for index, probability in enumerate((0.2, 0.9, 0.5)):
        commit = commits.upsert(
            Commit(
                repository_id=repository.id,
                commit_hash=f"{index}" * 40,
                committed_at=COMMITTED_AT,
            )
        )
        predictions.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=probability,
                risk_level=RiskLevel.MEDIUM.value,
            )
        )
    session.commit()

    ordered = [p.risk_probability for p in predictions.list_by_repository(repository.id)]
    assert ordered == [0.9, 0.5, 0.2]


def test_dataset_crud_and_upsert(session: Session) -> None:
    datasets = DatasetRepo(session)
    first = datasets.upsert(Dataset(dataset_key="kamei2013_activemq", name="Kamei 2013"))
    session.commit()
    second = datasets.upsert(
        Dataset(dataset_key="kamei2013_activemq", name="Kamei 2013（清洗后）", sample_count=12)
    )
    session.commit()

    assert datasets.count() == 1
    assert second.id == first.id
    assert second.sample_count == 12
    assert datasets.get_by_key("kamei2013_activemq") is first

    datasets.delete(first)
    session.commit()
    assert datasets.get_by_key("kamei2013_activemq") is None


def test_repository_upsert_keeps_skip_labeling_unless_given(session: Session) -> None:
    """skip_labeling 为空时保留已有仓库的原设置，显式传入才更新。"""
    repos = RepositoryRepo(session)
    created = repos.upsert(URL, skip_labeling=True)
    session.commit()
    assert created.skip_labeling is True

    resynced = repos.upsert(URL, max_commits=999)
    session.commit()
    assert resynced.skip_labeling is True

    updated = repos.upsert(URL, skip_labeling=False)
    session.commit()
    assert updated.skip_labeling is False
