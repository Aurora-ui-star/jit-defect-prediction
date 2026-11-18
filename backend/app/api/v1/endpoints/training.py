"""A1 训练批次接口：发起训练、查询批次状态。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.repository import Repository
from app.services import training_batches

router = APIRouter(tags=["training"])

DbSession = Annotated[Session, Depends(get_db)]


class TrainRequest(BaseModel):
    """训练请求：特征集、模型列表、切分比例与超参。"""

    feature_set: str = Field(default="kamei14", max_length=40)
    models: list[str] | None = None
    #: 可选：用上传数据集（CSV）的标签训练，只取能与本仓库特征匹配的提交
    dataset_id: int | None = None
    train_ratio: float = 0.8
    epochs: int | None = None
    learning_rate: float | None = None
    hidden: int | None = None
    hyperparams: dict[str, dict[str, Any]] | None = None
    #: 训练完成后是否自动用最优模型预测当前仓库（默认开启）
    auto_predict: bool = True


class ComparisonRequest(BaseModel):
    """两类特征集对比请求：模型、切分比例和超参与普通训练一致。"""

    models: list[str] | None = None
    train_ratio: float = 0.8
    epochs: int | None = None
    learning_rate: float | None = None
    hidden: int | None = None
    hyperparams: dict[str, dict[str, Any]] | None = None
    #: 训练完成后是否自动用最优模型预测当前仓库（默认开启）
    auto_predict: bool = True


@router.post("/repositories/{repository_id}/train", summary="发起训练批次")
def train(
    payload: TrainRequest,
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """只读已算好的特征训练所选模型；配置非法返回 TRAIN_CONFIG_INVALID。"""
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return success(
        training_batches.start_training(db, repository, payload.model_dump(), background=True)
    )


@router.post(
    "/repositories/{repository_id}/train-comparison",
    summary="发起两类特征集对比训练",
)
def train_comparison(
    payload: ComparisonRequest,
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """在相同提交切分上训练仅专家特征与专家 + 语义特征，供横向对比。"""
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return success(
        training_batches.start_comparison(db, repository, payload.model_dump(), background=True)
    )


@router.get(
    "/training-comparisons/{comparison_id}",
    summary="查询两类特征集对比训练",
)
def get_comparison(
    comparison_id: Annotated[str, Path(min_length=1, max_length=32)],
    db: DbSession,
) -> dict:
    """返回两侧批次状态、指标与切分信息。"""
    return success(training_batches.get_comparison(db, comparison_id))


@router.get("/training-batches/{batch_id}", summary="查询训练批次")
def get_batch(
    batch_id: Annotated[str, Path(min_length=1, max_length=36)],
    db: DbSession,
) -> dict:
    """返回批次状态、各模型指标与逐轮记录；批次不存在返回 TRAINING_BATCH_NOT_FOUND。"""
    return success(training_batches.get_batch(db, batch_id))


__all__ = ["router"]
