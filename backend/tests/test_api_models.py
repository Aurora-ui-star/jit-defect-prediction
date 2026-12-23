"""API-06 模型评估结果查询测试（任务 7.6）。

覆盖规格的两个场景：有数据时返回全部指标并标识生效模型、空库时返回空列表与总数 0；
另覆盖指标缺失（NULL）与排序稳定性两个边界。
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.models.user import User

TRAINED_AT = datetime(2026, 10, 1, 9, 0, 0)


def _model(
    session: Session,
    *,
    name: str,
    auc: float | None = None,
    f1: float | None = None,
    precision: float | None = None,
    mcc: float | None = None,
    recall_at_20pct_loc: float | None = None,
    popt: float | None = None,
    active: bool = False,
    model_type: str = "logistic",
    feature_set: str = "kamei14",
    repository_id: int | None = None,
    test_scores: dict | None = None,
    evaluated_at: datetime | None = TRAINED_AT,
) -> ModelRun:
    """造一条模型记录；指标全部可空，用于覆盖 NULL 分支。"""
    model = ModelRun(
        name=name,
        model_type=model_type,
        feature_set=feature_set,
        trained_at=TRAINED_AT,
        auc=auc,
        f1=f1,
        precision=precision,
        mcc=mcc,
        recall_at_20pct_loc=recall_at_20pct_loc,
        popt=popt,
        is_active=active,
        repository_id=repository_id,
        test_scores=test_scores,
        evaluated_at=evaluated_at,
    )
    session.add(model)
    session.commit()
    return model


def test_models_empty_returns_zero_total(client) -> None:
    """尚无任何模型记录：返回空列表与总数 0，不报错（规格场景）。"""
    body = client.get("/api/v1/models").json()

    assert body["code"] == 0
    assert body["data"]["total"] == 0
    assert body["data"]["items"] == []


def test_models_return_all_metrics(client, session: Session) -> None:
    """有数据时每条记录都要带齐 6 项评估指标、特征集与训练时间。"""
    _model(
        session,
        name="logistic_regression",
        auc=0.91,
        f1=0.72,
        precision=0.68,
        mcc=0.55,
        recall_at_20pct_loc=0.44,
        popt=0.33,
        active=True,
    )

    item = client.get("/api/v1/models").json()["data"]["items"][0]

    assert item["name"] == "logistic_regression"
    assert item["model_type"] == "logistic"
    assert item["feature_set"] == "kamei14"
    assert item["trained_at"] == "2026-10-01T09:00:00"
    assert item["auc"] == 0.91
    assert item["f1"] == 0.72
    assert item["precision"] == 0.68
    assert item["mcc"] == 0.55
    assert item["recall_at_20pct_loc"] == 0.44
    assert item["popt"] == 0.33
    assert item["is_active"] is True


def test_models_marks_only_the_active_model(client, session: Session) -> None:
    """当前生效模型必须被明确标识，且同一时刻只有一条。"""
    _model(session, name="active", auc=0.80, active=True)
    _model(session, name="inactive", auc=0.90)

    items = client.get("/api/v1/models").json()["data"]["items"]

    flags = {item["name"]: item["is_active"] for item in items}
    assert flags == {"active": True, "inactive": False}


def test_models_orders_by_auc_descending(client, session: Session) -> None:
    """默认按 AUC 降序，方便前端直接横向对比。"""
    _model(session, name="middle", auc=0.80)
    _model(session, name="best", auc=0.90)
    _model(session, name="worst", auc=0.70)

    names = [item["name"] for item in client.get("/api/v1/models").json()["data"]["items"]]

    assert names == ["best", "middle", "worst"]


def test_models_keeps_null_metrics_as_null(client, session: Session) -> None:
    """训练失败或未评估的指标返回 null，而不是省略字段或 500。"""
    _model(session, name="failed", auc=None)

    item = client.get("/api/v1/models").json()["data"]["items"][0]

    assert item["auc"] is None
    assert item["f1"] is None
    assert item["precision"] is None
    assert item["mcc"] is None
    assert item["recall_at_20pct_loc"] is None
    assert item["popt"] is None


def test_models_returns_eight_records_with_all_metrics(client, session: Session) -> None:
    """规格要求：一次训练产出的 8 种模型都能查到，且每条含全部评估指标。"""
    metric_keys = {"auc", "f1", "precision", "mcc", "recall_at_20pct_loc", "popt"}
    for index in range(8):
        _model(
            session,
            name=f"model-{index}",
            auc=0.60 + index / 100,
            f1=0.40 + index / 100,
            precision=0.50 + index / 100,
            mcc=0.30 + index / 100,
            recall_at_20pct_loc=0.20 + index / 100,
            popt=0.10 + index / 100,
        )

    data = client.get("/api/v1/models").json()["data"]

    assert data["total"] == 8
    assert len(data["items"]) == 8
    for item in data["items"]:
        assert metric_keys <= set(item)
        assert all(item[key] is not None for key in metric_keys)


def test_models_ties_are_ordered_by_id(client, session: Session) -> None:
    """AUC 并列时按 id 升序兜底，刷新后顺序不跳变。"""
    first = _model(session, name="first", auc=0.80)
    second = _model(session, name="second", auc=0.80)

    items = client.get("/api/v1/models").json()["data"]["items"]

    assert [item["id"] for item in items] == [first.id, second.id]


def test_models_metrics_param_filters_columns(client, session: Session) -> None:
    """metrics=auc,mcc 只返回勾选的指标列，其余指标字段省略（C2）。"""
    _model(
        session,
        name="filtered",
        auc=0.91,
        f1=0.72,
        precision=0.68,
        mcc=0.55,
        recall_at_20pct_loc=0.44,
        popt=0.33,
    )

    item = client.get("/api/v1/models?metrics=auc,mcc").json()["data"]["items"][0]

    assert item["auc"] == 0.91
    assert item["mcc"] == 0.55
    assert "f1" not in item
    assert "precision" not in item
    assert "recall_at_20pct_loc" not in item
    assert "popt" not in item
    # 固定字段不受过滤影响
    assert item["name"] == "filtered"
    assert item["model_type"] == "logistic"
    assert item["feature_set"] == "kamei14"
    assert item["is_active"] is False


def test_models_metrics_param_invalid_returns_400(client) -> None:
    """非法指标名返回 400 与 INVALID_METRIC，不静默忽略（C2）。"""
    response = client.get("/api/v1/models?metrics=auc,notametric")

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_METRIC"


def test_models_recompute_metrics_with_repository_threshold(client, session: Session) -> None:
    """C8：仓库阈值从 0.7 调到 0.5 后，F1 / Precision / Recall 跟着变，AUC 不变。"""
    repository = Repository(url="https://example.test/c8-threshold", defect_threshold=0.7)
    session.add(repository)
    session.commit()
    _model(
        session,
        name="with-scores",
        auc=0.86,
        f1=0.10,
        precision=0.10,
        repository_id=repository.id,
        test_scores={"labels": [1, 1, 0, 0, 0], "scores": [0.9, 0.6, 0.55, 0.2, 0.1]},
    )

    strict = client.get("/api/v1/models").json()["data"]["items"][0]
    assert strict["threshold"] == 0.7
    assert strict["recall"] == 0.5
    assert strict["auc"] == 0.86

    repository.defect_threshold = 0.5
    session.commit()

    loose = client.get("/api/v1/models").json()["data"]["items"][0]
    assert loose["threshold"] == 0.5
    assert loose["recall"] == 1.0
    # 放宽阈值多召回一个正例，但把一个负例判成正例，Precision 下降、F1 上升
    assert loose["precision"] == pytest.approx(2 / 3)
    assert loose["f1"] > strict["f1"]
    # AUC / effort-aware 指标与阈值无关
    assert loose["auc"] == strict["auc"]


def test_models_without_test_scores_report_stored_metrics(client, session: Session) -> None:
    """已评估的历史记录没有测试集打分：返回存值，recall / threshold 为 null。"""
    _model(session, name="legacy", auc=0.7, f1=0.42, precision=0.38, mcc=0.31)

    item = client.get("/api/v1/models").json()["data"]["items"][0]

    assert item["f1"] == 0.42
    assert item["precision"] == 0.38
    assert item["mcc"] == 0.31
    assert item["recall"] is None
    assert item["threshold"] is None


def test_models_unevaluated_returns_null_classification_metrics(client, session: Session) -> None:
    """训练完未评估的模型即使存了旧值也不输出，分类指标全为 null。"""
    _model(
        session,
        name="fresh",
        auc=None,
        f1=0.99,
        precision=0.99,
        mcc=0.99,
        test_scores={"labels": [1, 0], "scores": [0.9, 0.1]},
        evaluated_at=None,
    )

    item = client.get("/api/v1/models").json()["data"]["items"][0]

    assert item["f1"] is None
    assert item["precision"] is None
    assert item["mcc"] is None
    assert item["recall"] is None
    assert item["threshold"] is None


def test_dataset_training_unknown_dataset(client) -> None:
    response = client.post("/api/v1/models/dataset", json={"dataset_id": 9999})

    assert response.status_code == 404
    assert response.json()["code"] == "DATASET_NOT_FOUND"


def test_dataset_training_without_features_is_rejected(client, session: Session) -> None:
    """上传型数据集只有标签没有特征，不能独立训练。"""
    dataset = Dataset(dataset_key="upload-only", name="上传标签")
    session.add(dataset)
    session.commit()

    response = client.post("/api/v1/models/dataset", json={"dataset_id": dataset.id})

    assert response.status_code == 422
    assert response.json()["code"] == "DATASET_FEATURES_MISSING"


def test_dataset_training_forwards_principal_owner(
    client, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """接口要把当前账号交给训练服务，内置数据集的模型才会归属发起者。"""
    dataset = Dataset(dataset_key="upload-owner", name="归属校验")
    session.add(dataset)
    session.commit()
    captured: dict[str, object] = {}

    def fake_start(db, payload, *, owner_id=None):
        captured["owner_id"] = owner_id
        return {"batch_id": "batch-owner"}

    monkeypatch.setattr("app.api.v1.endpoints.models.start_dataset_training", fake_start)

    response = client.post("/api/v1/models/dataset", json={"dataset_id": dataset.id})

    assert response.status_code == 200
    assert response.json()["data"]["batch_id"] == "batch-owner"
    owner = session.query(User).filter(User.username == "tester").one()
    assert captured["owner_id"] == owner.id


def test_list_models_filters_by_feature_set(client, session) -> None:
    """feature_set 过滤生效：只返回该特征集的模型（BUG-013）。"""
    plain = _model(session, name="plain-1", feature_set="kamei14")
    rich = _model(session, name="rich-1", feature_set="kamei14+semantic")
    response = client.get("/api/v1/models?feature_set=kamei14")
    assert response.status_code == 200
    names = [item["name"] for item in response.json()["data"]["items"]]
    assert plain.name in names
    assert rich.name not in names


def test_list_models_rejects_unknown_feature_set(client) -> None:
    response = client.get("/api/v1/models?feature_set=unknown")
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_FEATURE_SET"


def test_list_models_paginates_when_size_given(client, session) -> None:
    """size 分页生效：返回条数等于 size，total 为全量（BUG-014）。"""
    for index in range(5):
        _model(session, name=f"page-{index}")
    response = client.get("/api/v1/models?size=2&page=1")
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["items"]) == 2
    assert data["total"] == 5
    assert data["size"] == 2
