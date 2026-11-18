"""A1 训练批次接口测试。"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import datetime, timedelta

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.session import build_engine
from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.repositories import RepositoryRepo
from app.services import training_batches

URL = "https://github.com/apache/activemq"
SAMPLES = 150


@pytest.fixture()
def engine(tmp_path) -> Iterator[Engine]:
    """本模块改用文件型 SQLite。

    后台训练会另起线程、另开 session；共享内存库使用 StaticPool 复用同一个
    sqlite3 连接，并发读写时后台线程可能直接异常退出，批次永远停在 PENDING。
    文件库允许独立连接，更接近生产 MySQL 的行为，也让本模块可以稳定并发测试。
    """
    url = f"sqlite+pysqlite:///{(tmp_path / 'training.db').as_posix()}"
    database = build_engine(Settings(database_url=url))
    Base.metadata.create_all(database)
    yield database
    database.dispose()


def _seed_repository(
    session: Session, *, labeled: bool = True, semantic: bool = False
) -> Repository:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    base = datetime(2025, 1, 1)
    for index in range(SAMPLES):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index:040x}",
            author=f"dev{index % 7}",
            committed_at=base + timedelta(days=index),
            lines_added=index % 10,
            lines_deleted=index % 5,
            is_defect_introducing=(index % 2 == 0) if labeled else None,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                f1_ns=index % 5,
                f2_nd=index % 4,
                f3_nf=index % 3,
                f4_entropy=0.1 + (index % 10) / 10,
                f5_la=index % 10,
                f6_ld=index % 7,
                f7_lt=index * 3,
                f8_fix=index % 2 == 0,
                f9_ndev=index % 6,
                f10_age=float(index % 30),
                f11_sexp=0.1 + (index % 9) / 20,
                f12_rexp=0.05 + (index % 5) / 20,
                f13_exp=0.3 + (index % 7) / 10,
                f14_nuc=index % 5,
                feature_set="kamei14+semantic" if semantic else "kamei14",
                semantic_vector=(
                    [float(index % 5), float(index % 3), 0.2, 0.8] if semantic else None
                ),
            )
        )
    session.commit()
    return repository


@pytest.fixture()
def background_session(engine, monkeypatch):
    """让后台训练线程与测试使用同一个数据库。"""
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(training_batches, "SessionLocal", factory)
    return factory


def _wait_batch(client, batch_id: str, timeout: float = 120.0) -> dict:
    """等批次结束。

    训练在后台线程里跑，CI 机器负载高时可能明显慢于本机；超时给到 120s，
    避免正常训练被误判为卡死。
    """
    deadline = time.monotonic() + timeout
    data: dict = {}
    while time.monotonic() < deadline:
        data = client.get(f"/api/v1/training-batches/{batch_id}").json()["data"]
        if data["status"] in {"DONE", "FAILED"}:
            return data
        time.sleep(0.1)
    raise AssertionError(f"训练批次未在 {timeout}s 内完成：{data}")


def test_train_single_model_runs_in_background(
    client, session, tmp_path, monkeypatch, background_session
) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "train_ratio": 0.8},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] in {"PENDING", "RUNNING", "DONE"}

    batch = _wait_batch(client, data["batch_id"])
    assert batch["status"] == "DONE"
    assert batch["split"] == {"train_samples": 120, "test_samples": 30}
    model = batch["models"][0]
    assert model["key"] == "logistic"
    assert model["status"] == "DONE"
    assert model["metrics"]["auc"] is not None
    # 分类指标按 0.5 判定阈值落库，并记录 Recall
    assert model["metrics"]["recall"] is not None
    assert model["metrics"]["threshold"] == pytest.approx(0.5)
    # 归一化区间只用训练集拟合，随模型保存
    normalization = batch["config"]["normalization"]
    assert normalization["method"] == "min-max"
    assert normalization["fit"] == "train_split"
    assert set(normalization["features"]) == {
        "NS",
        "ND",
        "NF",
        "Entropy",
        "LA",
        "LD",
        "LT",
        "FIX",
        "NDEV",
        "AGE",
        "SEXP",
        "REXP",
        "EXP",
        "NUC",
    }
    # 经典模型没有轮次概念
    assert model["history"] == []
    assert any(tmp_path.glob("*.pkl"))
    # 训练完成后自动登记唯一的生效模型
    # 先回滚：训练线程与本用例共用同一条 SQLite 内存连接，不结束旧事务会读到旧快照
    session.rollback()
    assert session.query(ModelRun).filter(ModelRun.is_active.is_(True)).count() == 1
    stored = session.get(ModelRun, model["model_run_id"])
    assert stored is not None
    # 测试集打分留给阈值变更后重算指标（C8）
    assert stored.test_scores is not None
    assert len(stored.test_scores["labels"]) == 30
    assert len(stored.test_scores["scores"]) == 30
    # 训练完成后自动用最优模型给本仓库预测，用户不用再手动走「预测」页
    auto = batch["config"]["auto_prediction"]
    assert auto["model_run_id"] == model["model_run_id"]
    assert auto["predicted"] == 150
    risk = client.get(f"/api/v1/repositories/{repository.id}/predictions?page=1&size=5")
    assert risk.status_code == 200, risk.text
    assert risk.json()["data"]["total"] == 150
    assert risk.json()["data"]["model_scope"] == "repo"


def test_train_comparison_uses_same_split_and_models(
    client, session, tmp_path, monkeypatch, background_session
) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session, semantic=True)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train-comparison",
        json={"models": ["logistic"], "train_ratio": 0.6},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["common_samples"] == SAMPLES
    assert len(data["batches"]) == 2

    batches = {
        item["feature_set"]: _wait_batch(client, item["batch_id"]) for item in data["batches"]
    }
    assert set(batches) == {"kamei14", "kamei14+semantic"}
    expert = batches["kamei14"]
    semantic = batches["kamei14+semantic"]
    assert expert["status"] == "DONE"
    assert semantic["status"] == "DONE"
    assert expert["split"] == semantic["split"]
    assert expert["models"][0]["metrics"]["auc"] is not None
    assert semantic["models"][0]["metrics"]["auc"] is not None
    assert expert["config"]["comparison_id"] == data["comparison_id"]
    assert semantic["config"]["comparison_id"] == data["comparison_id"]
    assert expert["config"]["auto_activate"] is False

    comparison = client.get(f"/api/v1/training-comparisons/{data['comparison_id']}").json()["data"]
    assert len(comparison["batches"]) == 2
    assert {item["config"]["feature_set"] for item in comparison["batches"]} == {
        "kamei14",
        "kamei14+semantic",
    }


def _model_metrics(client, model_id: int) -> dict:
    """通过接口读模型指标。

    训练在后台线程里写库，而测试夹具里的 session 与后台线程共用同一个 SQLite
    内存连接；直接 `session.get` 偶尔会读到旧快照。走接口让每次请求各用一份
    新会话，读到的就是已提交的值。
    """
    items = client.get("/api/v1/models").json()["data"]["items"]
    return next(item for item in items if item["id"] == model_id)


def test_threshold_change_recomputes_trained_model_metrics(
    client, session, tmp_path, monkeypatch, background_session
) -> None:
    """改阈值后，已训练模型的 F1/Recall 按测试集快照重算，而不是保留训练时的值。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        # 关闭训练后自动预测，本用例在验证「只训练不产出预测」时的阈值重分级
        json={"models": ["logistic"], "train_ratio": 0.8, "auto_predict": False},
    )
    batch = _wait_batch(client, response.json()["data"]["batch_id"])
    model_id = batch["models"][0]["model_run_id"]
    before = _model_metrics(client, model_id)
    assert before["threshold"] == pytest.approx(0.5)

    data = client.put(
        f"/api/v1/repositories/{repository.id}/threshold", json={"threshold": 0.9}
    ).json()["data"]

    # 本用例只训练、不产出预测，因此重分级条数为 0；阈值本身要写回仓库
    assert data["regraded"] == 0
    assert data["threshold"] == pytest.approx(0.9)
    after = _model_metrics(client, model_id)
    assert after["threshold"] == pytest.approx(0.9)
    # 阈值抬高后召回不可能上升
    assert after["recall"] <= before["recall"]
    # AUC 与排序无关的部分不变
    assert after["auc"] == pytest.approx(before["auc"])


def test_deep_model_persists_epoch_history(
    client, session, tmp_path, monkeypatch, background_session
) -> None:
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    pytest.importorskip("torch", reason='需要深度学习依赖：pip install -e ".[ml]"')
    from app.models.training_epoch import TrainingEpoch

    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["dnn"], "hyperparams": {"dnn": {"epochs": 2}}},
    )
    assert response.status_code == 200

    batch = _wait_batch(client, response.json()["data"]["batch_id"])
    history = batch["models"][0]["history"]
    assert history
    assert [point["epoch"] for point in history] == list(range(1, len(history) + 1))
    assert all(point["loss"] is not None for point in history)

    session.expire_all()
    assert session.query(TrainingEpoch).count() == len(history)


def test_concurrent_training_is_rejected(client, session) -> None:
    repository = _seed_repository(session)
    session.add(
        ModelRun(
            name="already-running",
            model_type="logistic",
            feature_set="kamei14",
            repository_id=repository.id,
            batch_id="running",
            status="PENDING",
            config={},
        )
    )
    session.commit()

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"]},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "REPO_ALREADY_ANALYZING"


def test_recover_marks_interrupted_batches(background_session, session) -> None:
    repository = _seed_repository(session)
    run = ModelRun(
        name="interrupted",
        model_type="logistic",
        feature_set="kamei14",
        repository_id=repository.id,
        batch_id="interrupted",
        status="PENDING",
        config={},
    )
    session.add(run)
    session.commit()

    assert training_batches.recover_interrupted_batches() == 1

    session.expire_all()
    assert session.get(ModelRun, run.id).status == "FAILED"


def test_train_rejects_invalid_ratio(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "train_ratio": 0.95},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "TRAIN_CONFIG_INVALID"


def test_train_rejects_unknown_model(client, session) -> None:
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["magic_net"]},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "TRAIN_CONFIG_INVALID"


def test_train_without_labeled_samples(client, session) -> None:
    repository = _seed_repository(session, labeled=False)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"]},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INSUFFICIENT_LABELED_SAMPLES"


def test_train_unknown_repository(client) -> None:
    response = client.post("/api/v1/repositories/9999/train", json={"models": ["logistic"]})

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_train_with_unknown_dataset(client, session) -> None:
    repository = _seed_repository(session)

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "dataset_id": 9999},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "DATASET_NOT_FOUND"


def test_train_with_unmatched_dataset(client, session) -> None:
    repository = _seed_repository(session)
    dataset = Dataset(dataset_key="upload-demo", name="Demo")
    session.add(dataset)
    session.flush()
    session.add(DatasetSample(dataset_id=dataset.id, commit_hash="f" * 40))
    session.commit()

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "dataset_id": dataset.id},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "INSUFFICIENT_LABELED_SAMPLES"


def test_train_with_matched_dataset_uses_uploaded_labels(
    client, session, tmp_path, monkeypatch, background_session
) -> None:
    """上传数据集的标签要真的参与训练，并回报匹配条数。"""
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    repository = _seed_repository(session, labeled=False)
    dataset = Dataset(dataset_key="upload-matched", name="Matched")
    session.add(dataset)
    session.flush()
    # 全部 150 个提交都有特征，按较密的正例率打标签（与仓库自身 SZZ 标注无关）。
    # 正例太稀会撞上「测试集正例 < 15」的门槛，那是另一个用例要覆盖的行为。
    for index in range(SAMPLES):
        session.add(
            DatasetSample(
                dataset_id=dataset.id,
                commit_hash=f"{index:040x}",
                is_defect_introducing=index % 2 == 0,
            )
        )
    session.commit()

    response = client.post(
        f"/api/v1/repositories/{repository.id}/train",
        json={"models": ["logistic"], "dataset_id": dataset.id},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["config"]["dataset_id"] == dataset.id
    assert data["config"]["uploaded_matched"] == SAMPLES

    batch = _wait_batch(client, data["batch_id"])
    assert batch["status"] == "DONE"


def test_batch_not_found(client) -> None:
    response = client.get("/api/v1/training-batches/not-exist")

    assert response.status_code == 404
    assert response.json()["code"] == "TRAINING_BATCH_NOT_FOUND"
