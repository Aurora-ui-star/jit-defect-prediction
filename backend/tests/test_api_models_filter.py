"""模型列表按仓库 / 作用域过滤的测试。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.repository import Repository


def _model(
    session: Session,
    name: str,
    *,
    repository_id: int | None = None,
    config: dict | None = None,
) -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="logistic",
        repository_id=repository_id,
        config=config,
        auc=0.7,
    )
    session.add(model)
    session.commit()
    return model


def test_models_filter_by_repository(client, session: Session) -> None:
    repository = Repository(url="https://github.com/demo/filter-models")
    session.add(repository)
    session.commit()
    repo_model = _model(session, "repo-model", repository_id=repository.id)
    _model(session, "global-model")
    _model(session, "dataset-model", config={"scope": "dataset", "dataset_key": "upload-1"})

    data = client.get("/api/v1/models", params={"repository_id": repository.id}).json()["data"]

    assert data["total"] == 1
    assert data["items"][0]["id"] == repo_model.id


def test_models_filter_by_scope(client, session: Session) -> None:
    repository = Repository(url="https://github.com/demo/filter-scope")
    session.add(repository)
    session.commit()
    _model(session, "repo-model", repository_id=repository.id)
    global_model = _model(session, "global-model")
    dataset_model = _model(
        session, "dataset-model", config={"scope": "dataset", "dataset_key": "upload-2"}
    )

    global_data = client.get("/api/v1/models", params={"scope": "global"}).json()["data"]
    dataset_data = client.get("/api/v1/models", params={"scope": "dataset"}).json()["data"]

    assert global_data["total"] == 1
    assert global_data["items"][0]["id"] == global_model.id
    assert dataset_data["total"] == 1
    assert dataset_data["items"][0]["id"] == dataset_model.id
