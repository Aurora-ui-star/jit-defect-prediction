"""A1 训练批次接口：发起训练、查询批次状态。"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.services import training_batches
from app.services.audit import record
from app.services.quotas import ensure_model_quota
from app.tenancy import owned_repository

router = APIRouter(tags=["training"])

DbSession = Annotated[Session, Depends(get_db)]


class TrainRequest(BaseModel):
    """训练请求：特征集、模型列表、切分比例与超参。"""

    feature_set: str = Field(default="kamei14", max_length=40)
    models: list[str] | None = None
    train_ratio: float = 0.8
    epochs: int | None = None
    learning_rate: float | None = None
    hidden: int | None = None
    hyperparams: dict[str, dict[str, Any]] | None = None
    #: 最优模型口径：auc（默认，整体排序）或 popt（有限审查预算下的收益）
    selection_metric: Literal["auc", "popt"] = "auc"


class ComparisonRequest(BaseModel):
    """两类特征集对比请求：模型、切分比例和超参与普通训练一致。"""

    models: list[str] | None = None
    train_ratio: float = 0.8
    epochs: int | None = None
    learning_rate: float | None = None
    hidden: int | None = None
    hyperparams: dict[str, dict[str, Any]] | None = None
    selection_metric: Literal["auc", "popt"] = "auc"


@router.post("/repositories/{repository_id}/train", summary="发起训练批次")
def train(
    principal: PrincipalDep,
    payload: TrainRequest,
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """只读已算好的特征训练所选模型；配置非法返回 TRAIN_CONFIG_INVALID。"""
    repository = owned_repository(db, principal, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    ensure_model_quota(db, principal.user_id)
    batch = training_batches.start_training(db, repository, payload.model_dump(), background=True)
    record(
        db,
        owner_id=principal.user_id,
        action="training.start",
        target_type="repository",
        target_id=repository.id,
        detail={"batch_id": batch.get("batch_id"), "models": len(batch.get("models", []))},
    )
    db.commit()
    return success(batch)


@router.post(
    "/repositories/{repository_id}/train-comparison",
    summary="发起两类特征集对比训练",
)
def train_comparison(
    principal: PrincipalDep,
    payload: ComparisonRequest,
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """在相同提交切分上训练仅专家特征与专家 + 语义特征，供横向对比。"""
    repository = owned_repository(db, principal, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return success(
        training_batches.start_comparison(db, repository, payload.model_dump(), background=True)
    )


def _ensure_batch_visible(db: Session, principal: PrincipalDep, payload: dict) -> None:
    """批次只对发起账号可见；内置数据集的批次保持公开只读。"""
    owner = principal.user_id
    if not get_settings().tenancy_enabled:
        return
    repository_id = payload.get("repository_id")
    if repository_id is not None:
        owned_repository(db, principal, int(repository_id))
        return
    owner_id = payload.get("owner_id")
    if owner_id is not None and int(owner_id) != owner:
        raise ApiError(ErrorCode.TRAINING_BATCH_NOT_FOUND)


@router.get(
    "/training-comparisons/{comparison_id}",
    summary="查询两类特征集对比训练",
)
def get_comparison(
    comparison_id: Annotated[str, Path(min_length=1, max_length=32)],
    db: DbSession,
    principal: PrincipalDep,
) -> dict:
    """返回两侧批次状态、指标与切分信息。"""
    result = training_batches.get_comparison(db, comparison_id)
    _ensure_batch_visible(db, principal, result)
    return success(result)


@router.get("/training-batches/{batch_id}", summary="查询训练批次")
def get_batch(
    batch_id: Annotated[str, Path(min_length=1, max_length=36)],
    db: DbSession,
    principal: PrincipalDep,
) -> dict:
    """返回批次状态、各模型指标与逐轮记录；批次不存在返回 TRAINING_BATCH_NOT_FOUND。"""
    result = training_batches.get_batch(db, batch_id)
    _ensure_batch_visible(db, principal, result)
    return success(result)


__all__ = ["router"]
