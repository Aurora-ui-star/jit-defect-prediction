"""集成测试的公共夹具（pytest）。"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
import requests

from test_support.server import current_user_id, db_factory, register_and_login, running_server


@pytest.fixture(scope="session")
def backend(tmp_path_factory) -> dict:
    """独立临时数据库 + 真实 uvicorn 进程。"""
    root = tmp_path_factory.mktemp("integration")
    db_path = root / "it.db"
    models_dir = root / "models"
    with running_server(db_path, models_dir) as base_url:
        yield {"base_url": base_url, "db_path": db_path, "models_dir": models_dir}


@pytest.fixture(scope="session")
def auth(backend) -> dict[str, str]:
    _, headers = register_and_login(backend["base_url"])
    return headers


@pytest.fixture(scope="session")
def seeded(backend, auth) -> dict:
    """造一个 200 条均衡样本的仓库，并通过 API 训练一个 logistic 模型。"""
    from app.models.commit import Commit
    from app.models.feature_vector import FeatureVector
    from app.models.repository import Repository

    base_url = backend["base_url"]
    owner_id = current_user_id(base_url, auth)
    Session = db_factory(backend["db_path"])
    with Session() as session:
        repository = Repository(
            url="https://github.com/integration/seeded-repo",
            status="DONE",
            max_commits=200,
            owner_id=owner_id,
        )
        session.add(repository)
        session.flush()
        base_time = datetime(2025, 1, 1)
        for index in range(200):
            commit = Commit(
                repository_id=repository.id,
                commit_hash=f"{30000 + index:040x}",
                author=f"dev{index % 5}",
                committed_at=base_time + timedelta(hours=index),
                is_defect_introducing=index % 2 == 0,
            )
            session.add(commit)
            session.flush()
            session.add(
                FeatureVector(
                    commit_id=commit.id,
                    f1_ns=index % 5,
                    f2_nd=index % 3,
                    f3_nf=index % 4,
                    f4_entropy=0.1 + (index % 9) / 10,
                    f5_la=index % 8,
                    f6_ld=index % 6,
                    f7_lt=index * 2,
                    f8_fix=index % 2 == 0,
                    f9_ndev=index % 5,
                    f10_age=float(index % 20),
                    f11_sexp=0.1 + (index % 7) / 20,
                    f12_rexp=0.05 + (index % 4) / 20,
                    f13_exp=0.3 + (index % 6) / 10,
                    f14_nuc=index % 4,
                )
            )
        session.commit()
        repository_id = repository.id

    response = requests.post(
        f"{base_url}/api/v1/repositories/{repository_id}/train",
        json={"models": ["logistic"], "train_ratio": 0.8},
        headers=auth,
        timeout=10,
    )
    response.raise_for_status()
    batch_id = response.json()["data"]["batch_id"]

    batch: dict = {}
    deadline = datetime.now().timestamp() + 120
    while datetime.now().timestamp() < deadline:
        batch = requests.get(
            f"{base_url}/api/v1/training-batches/{batch_id}", headers=auth, timeout=10
        ).json()["data"]
        if batch["status"] not in {"PENDING", "RUNNING"}:
            break
        import time

        time.sleep(0.5)
    assert batch.get("status") == "DONE", batch
    model_id = batch["models"][0]["model_run_id"]

    prediction = requests.post(
        f"{base_url}/api/v1/predictions/run",
        json={"model_run_id": model_id, "repository_id": repository_id},
        headers=auth,
        timeout=30,
    )
    prediction.raise_for_status()

    return {
        "repository_id": repository_id,
        "model_id": model_id,
        "batch_id": batch_id,
        "predicted": prediction.json()["data"]["predicted"],
    }


@pytest.fixture(scope="session")
def other_user(backend) -> dict[str, str]:
    _, headers = register_and_login(backend["base_url"])
    return headers
