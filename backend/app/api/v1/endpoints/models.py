"""API-06 查询模型评估结果。

返回全部模型记录的评估指标，供前端横向对比各模型表现，并标识当前生效模型。
无模型记录时返回空列表与总数 0，不报错。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.errors import success
from app.db.session import get_db
from app.services.model_runs import ModelEvaluation, list_model_evaluations

router = APIRouter(tags=["models"])

DbSession = Annotated[Session, Depends(get_db)]


def _evaluation_payload(evaluation: ModelEvaluation) -> dict:
    """把一条模型评估结果序列化为 API-06 列表项。"""
    return {
        "id": evaluation.id,
        "name": evaluation.name,
        "model_type": evaluation.model_type,
        "feature_set": evaluation.feature_set,
        "trained_at": evaluation.trained_at.isoformat(),
        "auc": evaluation.auc,
        "f1": evaluation.f1,
        "precision": evaluation.precision,
        "mcc": evaluation.mcc,
        "recall_at_20pct_loc": evaluation.recall_at_20pct_loc,
        "popt": evaluation.popt,
        "is_active": evaluation.is_active,
    }


@router.get("/models", summary="查询模型评估结果")
def list_models(db: DbSession) -> dict:
    """返回全部模型记录及其评估指标，按 AUC 降序（API-06）。"""
    evaluations = list_model_evaluations(db)
    return success(
        {
            "total": len(evaluations),
            "items": [_evaluation_payload(evaluation) for evaluation in evaluations],
        }
    )
