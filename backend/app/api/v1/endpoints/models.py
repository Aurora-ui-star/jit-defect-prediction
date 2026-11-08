"""API-06 查询模型评估结果（任务 7.6）。

返回全部 ``model_run`` 记录的名称、类型、特征集、训练时间与各项评估指标，
并以 ``is_active`` 标识当前生效模型，供趋势看板 / 模型对比页横向比较。
契约见《产品设计文档》2.8。
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import success
from app.db.session import get_db
from app.models.model_run import ModelRun
from app.services.global_model import train_global_model
from app.services.model_management import activate_model, delete_model
from app.services.model_runs import list_model_evaluations

router = APIRouter(tags=["models"])

DbSession = Annotated[Session, Depends(get_db)]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _model_payload(model: ModelRun) -> dict:
    """把一条模型记录序列化为 API-06 列表项。

    指标可能为 NULL（训练失败或尚未评估），原样返回 ``null`` 而不是省略字段，
    前端才能区分「没有这个指标」与「接口漏了这个字段」。
    """
    return {
        "id": model.id,
        "name": model.name,
        "model_type": model.model_type,
        "feature_set": model.feature_set,
        "trained_at": _iso(model.trained_at),
        "auc": model.auc,
        "f1": model.f1,
        "precision": model.precision,
        "mcc": model.mcc,
        "recall_at_20pct_loc": model.recall_at_20pct_loc,
        "popt": model.popt,
        "is_active": model.is_active,
        "repository_id": model.repository_id,
    }


@router.get("/models", summary="查询模型评估结果")
def list_models(db: DbSession) -> dict:
    """返回全部模型记录，按 AUC 降序排列，并标识当前生效模型（API-06）。

    空库时返回 ``{"total": 0, "items": []}``，不报错。
    """
    models = list_model_evaluations(db)
    return success(
        {
            "total": len(models),
            "items": [_model_payload(model) for model in models],
        }
    )


class GlobalTrainRequest(BaseModel):
    """全局模型训练请求：用所有仓库的样本训练跨仓库兜底模型。"""

    feature_set: str = Field(default="kamei14", max_length=40)
    models: list[str] | None = None
    train_ratio: float = 0.8
    epochs: int | None = None
    learning_rate: float | None = None
    hidden: int | None = None


@router.post("/models/global", summary="训练全局模型")
def train_global(payload: GlobalTrainRequest, db: DbSession) -> dict:
    """用所有仓库的已标注样本训练全局模型，训练完成后最优者自动生效。"""
    return success(train_global_model(db, payload.model_dump()))


@router.put("/models/{model_run_id}/activate", summary="切换生效模型")
def activate(model_run_id: Annotated[int, Path(ge=1)], db: DbSession) -> dict:
    """把指定模型置为生效；其余模型自动置为非生效。"""
    model = activate_model(db, model_run_id)
    return success(_model_payload(model))


@router.delete("/models/{model_run_id}", summary="删除模型记录")
def remove_model(model_run_id: Annotated[int, Path(ge=1)], db: DbSession) -> dict:
    """删除模型记录与产物；当前生效模型需先切换（MODEL_ACTIVE）。"""
    delete_model(db, model_run_id)
    return success({"deleted": model_run_id})


__all__ = ["router"]
