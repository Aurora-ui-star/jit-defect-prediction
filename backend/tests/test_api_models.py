"""API-06 模型评估结果查询测试（任务 5.7 / 7.6）。

覆盖：8 条记录且每条含全部评估指标、按 AUC 降序、生效模型被标识、无记录时返回空列表。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun, ModelType

MODEL_TYPES = [member.value for member in ModelType]

EXPECTED_FIELDS = {
    "id",
    "name",
    "model_type",
    "feature_set",
    "trained_at",
    "auc",
    "f1",
    "precision",
    "mcc",
    "recall_at_20pct_loc",
    "popt",
    "is_active",
}


def _seed_models(session: Session, *, count: int = 8, active_index: int = 0) -> list[ModelRun]:
    """造 count 条模型记录，AUC 依次递减，仅 active_index 那条生效。"""
    base = datetime(2026, 9, 1, 12, 0)
    models = [
        ModelRun(
            name=f"{model_type}-v1",
            model_type=model_type,
            feature_set=FeatureSet.KAMEI14.value,
            trained_at=base + timedelta(hours=index),
            auc=0.90 - index * 0.01,
            f1=0.70,
            precision=0.72,
            mcc=0.45,
            recall_at_20pct_loc=0.60,
            popt=0.55,
            is_active=index == active_index,
        )
        for index, model_type in enumerate(MODEL_TYPES[:count])
    ]
    session.add_all(models)
    session.commit()
    return models


def test_returns_all_models_with_every_metric(client, session: Session) -> None:
    """任务 5.7：返回 8 条记录，每条含全部评估指标。"""
    _seed_models(session)

    response = client.get("/api/v1/models")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["total"] == 8
    items = body["data"]["items"]
    assert len(items) == 8
    assert set(items[0]) == EXPECTED_FIELDS


def test_marks_exactly_one_active_model(client, session: Session) -> None:
    """当前生效模型被明确标识，且只有一个。"""
    _seed_models(session, active_index=2)

    items = client.get("/api/v1/models").json()["data"]["items"]

    assert sum(1 for item in items if item["is_active"]) == 1
    assert items[2]["is_active"] is True


def test_orders_by_auc_descending(client, session: Session) -> None:
    """按 AUC 降序返回，便于横向对比。"""
    _seed_models(session)

    items = client.get("/api/v1/models").json()["data"]["items"]
    aucs = [item["auc"] for item in items]

    assert aucs == sorted(aucs, reverse=True)


def test_empty_list_when_no_models(client) -> None:
    """尚无模型记录时返回总数 0 与空列表，不报错。"""
    response = client.get("/api/v1/models")

    assert response.status_code == 200
    assert response.json()["data"] == {"total": 0, "items": []}
