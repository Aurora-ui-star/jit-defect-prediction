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
from app.repositories import RepositoryRepo
from app.services.model_management import cleanup_orphan_artifacts


def _model(
    session: Session,
    *,
    name: str,
    active: bool = False,
    repository_id: int | None = None,
    owner_id: int | None = None,
) -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="logistic",
        is_active=active,
        repository_id=repository_id,
        owner_id=owner_id,
    )
    session.add(model)
    session.commit()
    return model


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
    stored = session.get(ModelRun, model_id)
    assert stored is not None and stored.deleted_at is not None
    assert not artifact.exists()


def test_delete_active_model_is_allowed(client, session: Session, tmp_path, monkeypatch) -> None:
    """生效模型不再拒绝删除。

    手动切换入口已经去掉，若仍拒绝删除，用户就永远删不掉当前生效的那个模型。
    """
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session, name="only-active", active=True)
    model_id = model.id

    response = client.delete(f"/api/v1/models/{model_id}")

    assert response.status_code == 200
    session.expire_all()
    stored = session.get(ModelRun, model_id)
    assert stored is not None and stored.deleted_at is not None


def test_delete_active_model_promotes_successor(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """删掉生效模型时，同组里 AUC 最高的另一条自动接替，不留空档。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    active = _model(session, name="active", active=True)
    active.auc = 0.70
    weaker = _model(session, name="weaker", active=False)
    weaker.auc = 0.60
    stronger = _model(session, name="stronger", active=False)
    stronger.auc = 0.80
    session.commit()
    stronger_id = stronger.id
    active_id = active.id

    response = client.delete(f"/api/v1/models/{active_id}")

    assert response.status_code == 200
    session.expire_all()
    # 接替的是 AUC 更高的那条，而不是 id 顺序上的下一条
    assert session.get(ModelRun, stronger_id).is_active is True


def test_delete_active_global_model_does_not_promote_other_owner(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """全局模型接替不能跨账号：删掉账号 A 的生效模型不能把账号 B 的模型顶上去。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    active = _model(session, name="owner1-active", active=True, owner_id=1)
    other = _model(session, name="owner2-global", active=False, owner_id=2)
    other.auc = 0.99
    session.commit()
    other_id = other.id

    response = client.delete(f"/api/v1/models/{active.id}")

    assert response.status_code == 200
    session.expire_all()
    assert session.get(ModelRun, other_id).is_active is False


def test_delete_active_model_does_not_cross_algorithm(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """接替只在同算法同特征集里选：跨算法会让预测口径悄悄改变。"""
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    active = _model(session, name="logistic-active", active=True)
    other = _model(session, name="dnn-higher", active=False)
    other.model_type = "dnn"
    other.auc = 0.95
    session.commit()
    other_id = other.id

    response = client.delete(f"/api/v1/models/{active.id}")

    assert response.status_code == 200
    session.expire_all()
    # 不同算法的模型不该被顶上生效位
    assert session.get(ModelRun, other_id).is_active is False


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
