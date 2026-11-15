"""调试概览接口测试（变更 add-debug-console 的 1.1 / 4.1）。

重点覆盖两类容易回归的问题：

1. 模型归属必须按 ``repository_id`` 解析，不能按模型名里是否含仓库编号猜测；
2. 语义消融必须同时返回「仅专家」与「专家 + 语义」两组结果。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.api.v1.endpoints import debug
from app.models.commit import Commit
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.offline.features import ALL_FEATURES
from app.offline.samples import Sample
from app.repositories import RepositoryRepo


def _repo(session: Session, url: str) -> Repository:
    repository = RepositoryRepo(session).upsert(url)
    session.commit()
    return repository


def _commit(
    session: Session,
    repository: Repository,
    index: int,
    *,
    label: bool,
    semantic: bool = False,
) -> Commit:
    commit = Commit(
        repository_id=repository.id,
        commit_hash=f"{repository.id:02d}{index:038d}",
        author="tester",
        committed_at=datetime(2026, 1, 1) + timedelta(days=index),
        is_defect_introducing=label,
    )
    session.add(commit)
    session.flush()
    session.add(
        FeatureVector(
            commit_id=commit.id,
            f1_ns=index % 3,
            f2_nd=index % 4,
            f3_nf=index % 5,
            f4_entropy=0.1 * (index % 6),
            f5_la=index,
            f6_ld=index // 2,
            f7_lt=100 + index,
            f8_fix=label,
            f9_ndev=index % 7,
            f10_age=float(index),
            f11_sexp=0.01 * index,
            f12_rexp=0.02 * index,
            f13_exp=0.03 * index,
            f14_nuc=index % 2,
            semantic_vector=[float(index + dim) for dim in range(4)] if semantic else None,
        )
    )
    return commit


def test_overview_uses_repository_id_not_model_name(
    client, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """其他仓库即使模型名里带本仓库编号，也不能出现在调试结果里。"""
    repository_a = _repo(session, "https://github.com/apache/activemq")
    repository_b = _repo(session, "https://github.com/apache/lucene")
    commit = _commit(session, repository_a, 1, label=True)

    repo_model = ModelRun(
        name="logistic",
        model_type="logistic",
        repository_id=repository_a.id,
        auc=0.81,
        is_active=True,
    )
    # 旧实现按 name LIKE '%-{repository_a.id}-%' 查询，会把这条错误地算给仓库 A
    other_model = ModelRun(
        name=f"logistic-{repository_a.id}-other",
        model_type="random_forest",
        repository_id=repository_b.id,
        auc=0.79,
    )
    global_model = ModelRun(
        name="global-logistic",
        model_type="naive_bayes",
        repository_id=None,
        auc=0.75,
    )
    session.add_all([repo_model, other_model, global_model])
    session.flush()
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=repo_model.id,
            risk_probability=0.9,
            risk_level="HIGH",
        )
    )
    session.commit()

    monkeypatch.setattr(
        debug,
        "_ablation",
        lambda samples, semantic_dim: {
            "available": False,
            "reason": "测试中不重复训练消融模型",
        },
    )

    response = client.get(f"/api/v1/debug/overview?repository_id={repository_a.id}")

    assert response.status_code == 200
    data = response.json()["data"]
    models = {item["model_type"]: item for item in data["models"]}
    assert set(models) == {"logistic", "naive_bayes"}
    assert models["logistic"]["id"] == repo_model.id
    assert models["logistic"]["scope"] == "repo"
    assert models["logistic"]["is_current"] is True
    assert models["naive_bayes"]["scope"] == "global"
    assert data["commits"] == {"total": 1, "labeled": 1, "defects": 1}
    assert data["predictions"] == {"total": 1, "by_level": {"HIGH": 1}}


def test_ablation_returns_both_feature_sets() -> None:
    """同一时间切分下必须给出两组结果，便于判断语义特征是否带来增益。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖（pip install -e ".[ml]"）')

    samples: list[Sample] = []
    for index in range(40):
        label = bool(index % 2)
        features = {
            name: float((index + position) % 7) for position, name in enumerate(ALL_FEATURES)
        }
        features.update(
            {
                f"s{dim}": float((3.0 if label else -3.0) + (index % 3) * 0.1 + dim * 0.01)
                for dim in range(8)
            }
        )
        samples.append(
            Sample(
                commit_hash=f"{index:040d}",
                committed_at=datetime(2026, 1, 1) + timedelta(days=index),
                features=features,
                label=label,
            )
        )

    result = debug._ablation(samples, semantic_dim=8)

    assert result["available"] is True
    assert result["train"] == 32
    assert result["test"] == 8
    assert [item["feature_set"] for item in result["results"]] == [
        "kamei14",
        "kamei14+semantic",
    ]
    assert [item["features"] for item in result["results"]] == [14, 22]
    assert all(item["available"] for item in result["results"])
    assert result["results"][1]["auc"] > result["results"][0]["auc"]


def test_ablation_uses_common_samples_when_semantic_is_partial() -> None:
    """部分提交没有语义向量时，消融应退到公共样本，而不是因缺列直接报错。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖（pip install -e ".[ml]"）')

    samples: list[Sample] = []
    for index in range(40):
        has_semantic = index % 2 == 0
        label = bool((index // 2) % 2) if has_semantic else bool(index % 2)
        features = {
            name: float((index + position) % 7) for position, name in enumerate(ALL_FEATURES)
        }
        if has_semantic:
            features.update(
                {
                    f"s{dim}": float((3.0 if label else -3.0) + (index % 3) * 0.1 + dim * 0.01)
                    for dim in range(8)
                }
            )
        samples.append(
            Sample(
                commit_hash=f"{index:040d}",
                committed_at=datetime(2026, 1, 1) + timedelta(days=index),
                features=features,
                label=label,
            )
        )

    result = debug._ablation(samples, semantic_dim=8)

    assert result["available"] is True
    # 只有偶数索引的 20 条样本同时具备专家与语义特征
    assert result["train"] + result["test"] == 20
    assert [item["feature_set"] for item in result["results"]] == [
        "kamei14",
        "kamei14+semantic",
    ]


def test_overview_unknown_repository_returns_not_found(client) -> None:
    response = client.get("/api/v1/debug/overview?repository_id=9999")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"
