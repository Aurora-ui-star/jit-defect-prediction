"""B8/B9 模型生效切换、删除与产物清理接口测试。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.cleaning_run import CleaningRun
from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import ModelRunRepo, RepositoryRepo
from app.services.model_management import cleanup_orphan_artifacts


def _model(
    session: Session,
    *,
    name: str,
    active: bool = False,
    repository_id: int | None = None,
) -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="logistic",
        is_active=active,
        repository_id=repository_id,
    )
    session.add(model)
    session.commit()
    return model


def test_activate_model_switches_flag(client, session: Session) -> None:
    first = _model(session, name="first", active=True)
    second = _model(session, name="second")

    data = client.put(f"/api/v1/models/{second.id}/activate").json()["data"]

    session.expire_all()
    assert data["is_active"] is True
    assert ModelRunRepo(session).get_active().id == second.id
    assert session.get(ModelRun, first.id).is_active is False


def test_activate_model_only_clears_same_scope(client, session: Session) -> None:
    """切换某仓库的生效模型，不得牵连其它仓库与全局模型的生效标记。"""
    repo_a = RepositoryRepo(session).upsert("https://github.com/apache/scope-a")
    repo_b = RepositoryRepo(session).upsert("https://github.com/apache/scope-b")
    session.commit()
    global_model = _model(session, name="global", active=True)
    repo_b_model = _model(session, name="b-model", active=True, repository_id=repo_b.id)
    old_a = _model(session, name="a-old", active=True, repository_id=repo_a.id)
    new_a = _model(session, name="a-new", repository_id=repo_a.id)

    client.put(f"/api/v1/models/{new_a.id}/activate")

    session.expire_all()
    assert session.get(ModelRun, old_a.id).is_active is False
    assert session.get(ModelRun, new_a.id).is_active is True
    # 其它作用域原封不动
    assert session.get(ModelRun, repo_b_model.id).is_active is True
    assert session.get(ModelRun, global_model.id).is_active is True
    # 每个作用域至多一个生效模型
    assert ModelRunRepo(session).get_active_for_repository(repo_a.id).id == new_a.id
    assert ModelRunRepo(session).get_active_for_repository(repo_b.id).id == repo_b_model.id
    assert ModelRunRepo(session).get_active().id == global_model.id


def test_activate_unknown_model(client) -> None:
    response = client.put("/api/v1/models/9999/activate")

    assert response.status_code == 404
    assert response.json()["code"] == "MODEL_RUN_NOT_FOUND"


def test_delete_model_removes_record_and_artifact(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session, name="to-delete")
    model_id = model.id
    artifact = tmp_path / f"{model_id}.pkl"
    artifact.write_bytes(b"model")

    response = client.delete(f"/api/v1/models/{model_id}")

    assert response.status_code == 200
    session.expire_all()
    assert session.get(ModelRun, model_id) is None
    assert not artifact.exists()


def test_delete_active_model_is_rejected(client, session: Session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session, name="active", active=True)

    response = client.delete(f"/api/v1/models/{model.id}")

    assert response.status_code == 409
    assert response.json()["code"] == "MODEL_ACTIVE"
    assert session.get(ModelRun, model.id) is not None


def test_delete_dataset(client, session: Session) -> None:
    dataset = Dataset(dataset_key="demo", name="Demo")
    session.add(dataset)
    session.flush()
    session.add(DatasetSample(dataset_id=dataset.id, commit_hash="a" * 40))
    session.commit()
    dataset_id = dataset.id

    response = client.delete(f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 200
    session.expire_all()
    assert session.get(Dataset, dataset_id) is None
    assert session.query(DatasetSample).filter_by(dataset_id=dataset_id).count() == 0


def test_delete_unknown_dataset(client) -> None:
    response = client.delete("/api/v1/datasets/9999")

    assert response.status_code == 404
    assert response.json()["code"] == "DATASET_NOT_FOUND"


def test_delete_repository_cascades(client, session: Session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = RepositoryRepo(session).upsert("https://github.com/apache/activemq")
    session.commit()
    model = ModelRun(name="repo-model", model_type="logistic", repository_id=repository.id)
    session.add(model)
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="a" * 40,
        committed_at=datetime(2026, 1, 1),
    )
    session.add(commit)
    session.flush()
    session.add(FeatureVector(commit_id=commit.id))
    session.add(
        CleaningRun(
            repository_id=repository.id,
            steps=["dedupe"],
            before={"total": 1, "labeled": 1, "defects": 0},
            after={"total": 1, "labeled": 1, "defects": 0},
        )
    )
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.9,
            risk_level="HIGH",
        )
    )
    session.commit()
    artifact = tmp_path / f"{model.id}.pkl"
    artifact.write_bytes(b"model")
    repository_id, model_id = repository.id, model.id

    response = client.delete(f"/api/v1/repositories/{repository_id}")

    assert response.status_code == 200
    assert response.json()["data"]["deleted_models"] == [model_id]
    session.expire_all()
    assert session.get(Repository, repository_id) is None
    assert session.get(ModelRun, model_id) is None
    assert session.query(CleaningRun).filter_by(repository_id=repository_id).count() == 0
    assert not artifact.exists()


def test_cleanup_orphan_artifacts(session: Session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session, name="kept")
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    (tmp_path / "999.pkl").write_bytes(b"orphan")
    (tmp_path / "not-a-model.pkl").write_bytes(b"ignored")

    removed = cleanup_orphan_artifacts(session)

    assert removed == 1
    assert (tmp_path / f"{model.id}.pkl").exists()
    assert not (tmp_path / "999.pkl").exists()


def test_cleanup_does_nothing_when_database_is_empty(
    session: Session, tmp_path, monkeypatch
) -> None:
    """库为空时无法区分「孤儿」与「连错库」，必须一个文件都不删。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    (tmp_path / "1.pkl").write_bytes(b"model")
    (tmp_path / "2.pkl").write_bytes(b"model")

    removed = cleanup_orphan_artifacts(session)

    assert removed == 0
    assert (tmp_path / "1.pkl").exists()
    assert (tmp_path / "2.pkl").exists()
