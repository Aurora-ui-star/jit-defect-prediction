"""A2 全局模型与模型来源标注测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.models.user import User
from app.repositories import RepositoryRepo


def _seed_repos(session: Session, *, repos: int = 2, per_repo: int = 80) -> list[Repository]:
    created: list[Repository] = []
    base = datetime(2025, 1, 1)
    for repo_index in range(repos):
        repository = RepositoryRepo(session).upsert(f"https://github.com/apache/repo{repo_index}")
        session.commit()
        created.append(repository)
        for index in range(per_repo):
            commit = Commit(
                repository_id=repository.id,
                commit_hash=f"{repo_index:02d}{index:038x}",
                author=f"dev{index % 5}",
                committed_at=base + timedelta(days=repo_index * per_repo + index),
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
    return created


def test_train_global_model(client, session, tmp_path, monkeypatch) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repositories = _seed_repos(session)
    # 先让 0 号仓库有一个生效模型：训练全局模型后它必须仍然生效，
    # 否则该仓库的风险列表会在全局训练之后突然「无模型可用」
    repo_model = ModelRun(
        name="repo-zero",
        model_type="logistic",
        repository_id=repositories[0].id,
        auc=0.61,
        is_active=True,
    )
    session.add(repo_model)
    session.commit()

    response = client.post("/api/v1/models/global", json={"models": ["logistic"]})

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["repository_id"] is None
    # 训练不计算指标，只有评估后才写 AUC / evaluated_at
    assert data["auc"] is None
    assert data["evaluated_at"] is None
    # 尚无全局生效模型时，训练结束登记一个默认模型
    assert data["is_active"] is True

    session.expire_all()
    assert session.get(ModelRun, repo_model.id).is_active is True
    stored = session.get(ModelRun, data["id"])
    assert stored is not None
    assert stored.evaluated_at is None
    assert stored.auc is None
    assert len(stored.test_scores["effort"]) == len(stored.test_scores["labels"]) > 0
    assert stored.test_scores["labels"] and stored.test_scores["scores"]

    evaluated = client.post(f"/api/v1/models/{data['id']}/evaluate")
    assert evaluated.status_code == 200, evaluated.text
    assert evaluated.json()["data"]["metrics"]["auc"] is not None
    session.expire_all()
    assert session.get(ModelRun, data["id"]).evaluated_at is not None


def test_train_global_model_uses_requested_repositories_and_hyperparams(
    client, session, tmp_path, monkeypatch
) -> None:
    """全局训练只使用指定仓库，并把仓库范围与超参记录到模型配置。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repositories = _seed_repos(session, repos=3, per_repo=80)
    selected = [repositories[0].id, repositories[1].id]

    response = client.post(
        "/api/v1/models/global",
        json={
            "models": ["logistic"],
            "repository_ids": selected,
            "hyperparams": {"logistic": {"C": 0.5}},
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    session.expire_all()
    run = session.scalars(select(ModelRun).where(ModelRun.batch_id == data["batch_id"])).first()
    assert run is not None
    assert run.config["repository_ids"] == selected
    assert run.config["hyperparams"]["logistic"]["C"] == 0.5
    # 两个仓库 160 条样本，8:2 切分
    assert run.config["split"] == {"train_samples": 128, "test_samples": 32}


def test_train_global_keeps_existing_global_and_dataset_active(
    client, session, tmp_path, monkeypatch
) -> None:
    """全局训练既不覆盖已有全局生效模型，也不清掉数据集模型的生效标记。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    _seed_repos(session, repos=2, per_repo=100)
    owner_id = session.scalar(select(User.id).where(User.username == "tester"))
    existing_global = ModelRun(
        name="global-existing",
        model_type="xgboost",
        repository_id=None,
        owner_id=owner_id,
        auc=0.01,
        evaluated_at=datetime(2026, 1, 1),
        status="DONE",
        is_active=True,
    )
    dataset_model = ModelRun(
        name="dataset-existing",
        model_type="logistic",
        repository_id=None,
        owner_id=owner_id,
        config={"scope": "dataset", "dataset_key": "demo"},
        auc=0.8,
        evaluated_at=datetime(2026, 1, 1),
        status="DONE",
        is_active=True,
    )
    session.add_all([existing_global, dataset_model])
    session.commit()

    response = client.post("/api/v1/models/global", json={"models": ["logistic"]})

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["is_active"] is False
    session.expire_all()
    assert session.get(ModelRun, existing_global.id).is_active is True
    assert session.get(ModelRun, dataset_model.id).is_active is True

    # 评估后才按 AUC 比较：新模型优于旧全局模型 → 替换生效
    evaluated = client.post(f"/api/v1/models/{data['id']}/evaluate")
    assert evaluated.status_code == 200, evaluated.text
    session.expire_all()
    assert session.get(ModelRun, data["id"]).is_active is True
    assert session.get(ModelRun, existing_global.id).is_active is False
    assert session.get(ModelRun, dataset_model.id).is_active is True


def test_train_global_model_ignores_other_account_samples(
    client, session, tmp_path, monkeypatch
) -> None:
    """全局训练不能把别的账号仓库样本训进当前账号的模型。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repositories = _seed_repos(session)
    for repository in repositories:
        repository.owner_id = 999
    session.commit()

    response = client.post("/api/v1/models/global", json={"models": ["logistic"]})

    assert response.status_code == 422
    assert response.json()["code"] == "INSUFFICIENT_LABELED_SAMPLES"


def test_train_global_model_rejects_unknown_model(client, session) -> None:
    _seed_repos(session)

    response = client.post("/api/v1/models/global", json={"models": ["magic"]})

    assert response.status_code == 400
    assert response.json()["code"] == "TRAIN_CONFIG_INVALID"


def test_train_global_model_without_samples(client) -> None:
    response = client.post("/api/v1/models/global", json={"models": ["logistic"]})

    assert response.status_code == 422
    assert response.json()["code"] == "INSUFFICIENT_LABELED_SAMPLES"


def _seed_prediction(session: Session, *, repository_id: int | None) -> Repository:
    repository = RepositoryRepo(session).upsert("https://github.com/apache/activemq")
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="a" * 40,
        author="alice",
        committed_at=datetime(2026, 1, 1),
    )
    model = ModelRun(
        name="global-logistic-a" if repository_id is None else "logistic-1-1",
        model_type="logistic",
        repository_id=repository_id,
        auc=0.8,
        is_active=repository_id is None,
    )
    session.add_all([commit, model])
    session.flush()
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.9,
            risk_level="HIGH",
        )
    )
    session.commit()
    return repository


def test_risk_list_marks_global_scope(client, session: Session) -> None:
    repository = _seed_prediction(session, repository_id=None)

    data = client.get(f"/api/v1/repositories/{repository.id}/predictions").json()["data"]

    assert data["model_scope"] == "global"
    assert data["total"] == 1


def test_risk_list_marks_dataset_scope(client, session: Session) -> None:
    """数据集模型产出的预测，作用域必须是 dataset，而不是 global。"""
    repository = RepositoryRepo(session).upsert("https://github.com/apache/activemq")
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="d" * 40,
        author="dave",
        committed_at=datetime(2026, 1, 4),
    )
    model = ModelRun(
        name="dataset-logistic-a",
        model_type="logistic",
        repository_id=None,
        config={"scope": "dataset", "dataset_key": "upload-demo"},
        auc=0.8,
    )
    session.add_all([commit, model])
    session.flush()
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.7,
            risk_level="HIGH",
        )
    )
    session.commit()

    data = client.get(f"/api/v1/repositories/{repository.id}/predictions").json()["data"]

    assert data["model_scope"] == "dataset"


def test_risk_list_marks_repo_scope(client, session: Session) -> None:
    # 先建仓库再让模型归属它
    repository = RepositoryRepo(session).upsert("https://github.com/apache/activemq")
    session.commit()
    commit = Commit(
        repository_id=repository.id,
        commit_hash="b" * 40,
        author="bob",
        committed_at=datetime(2026, 1, 2),
    )
    model = ModelRun(
        name="logistic-repo",
        model_type="logistic",
        repository_id=repository.id,
        auc=0.9,
    )
    session.add_all([commit, model])
    session.flush()
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.8,
            risk_level="HIGH",
        )
    )
    session.commit()

    data = client.get(f"/api/v1/repositories/{repository.id}/predictions").json()["data"]

    assert data["model_scope"] == "repo"


def test_risk_list_marks_cross_scope(client, session: Session) -> None:
    """A 仓库模型在 B 仓库产出的预测，必须能在 B 仓库的列表里看到（原 bug 的反例）。"""
    source = RepositoryRepo(session).upsert("https://github.com/apache/source-repo")
    target = RepositoryRepo(session).upsert("https://github.com/apache/target-repo")
    session.commit()
    commit = Commit(
        repository_id=target.id,
        commit_hash="c" * 40,
        author="carol",
        committed_at=datetime(2026, 1, 3),
    )
    model = ModelRun(
        name="logistic-source",
        model_type="logistic",
        repository_id=source.id,
        auc=0.77,
        is_active=True,
    )
    session.add_all([commit, model])
    session.flush()
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.66,
            risk_level="HIGH",
        )
    )
    session.commit()

    data = client.get(f"/api/v1/repositories/{target.id}/predictions").json()["data"]

    assert data["total"] == 1
    assert data["model_scope"] == "cross"
    assert data["model_source_repository_id"] == source.id
    assert data["model_run_id"] == model.id

    # 提交详情、分布、导出取到同一个模型，否则详情页显示的概率会和列表对不上
    detail = client.get(f"/api/v1/commits/{'c' * 40}").json()["data"]
    assert detail["model_run_id"] == model.id
    assert detail["risk_probability"] == 0.66

    distribution = client.get(f"/api/v1/repositories/{target.id}/risk-distribution").json()["data"]
    assert distribution["model_scope"] == "cross"

    export = client.get(
        f"/api/v1/repositories/{target.id}/predictions/export",
    )
    assert export.headers["X-Model-Scope"] == "cross"
    assert export.headers["X-Model-Run-Id"] == str(model.id)

    # 看板（趋势）也走同一口径
    trend = client.get(
        f"/api/v1/repositories/{target.id}/trend",
        params={"granularity": "month"},
    ).json()["data"]
    assert trend["model_run_id"] == model.id
    assert trend["model_scope"] == "cross"
