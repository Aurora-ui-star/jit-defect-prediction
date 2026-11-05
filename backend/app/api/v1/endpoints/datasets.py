"""API-07：导入公开数据集（POST /api/v1/datasets/import）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import success
from app.db.session import get_db
from app.offline.datasets import import_dataset
from app.services.model_management import delete_dataset

router = APIRouter(tags=["datasets"])

DbSession = Annotated[Session, Depends(get_db)]


class ImportDatasetRequest(BaseModel):
    """API-07 请求体（见《产品设计文档》2.9）。"""

    dataset_key: str = Field(min_length=1, max_length=80)
    name: str | None = Field(default=None, max_length=100)
    source_url: str | None = None
    label_scheme: str | None = None
    clean: bool = True


@router.post("/datasets/import", summary="导入公开数据集")
def import_public_dataset(payload: ImportDatasetRequest, db: DbSession) -> dict:
    """导入受支持的公开数据集并登记其来源、标签体系与质量结论。"""
    dataset = import_dataset(
        db,
        payload.dataset_key,
        name=payload.name,
        source_url=payload.source_url,
        label_scheme=payload.label_scheme,
        clean=payload.clean,
    )
    return success(
        {
            "dataset_key": dataset.dataset_key,
            "name": dataset.name,
            "source_url": dataset.source_url,
            "label_scheme": dataset.label_scheme,
            "sample_count": dataset.sample_count,
            "quality_note": dataset.quality_note,
            "imported_at": dataset.imported_at.isoformat(),
        }
    )


@router.delete("/datasets/{dataset_id}", summary="删除数据集登记")
def remove_dataset(
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    db: DbSession,
) -> dict:
    """删除数据集登记记录；不存在返回 DATASET_NOT_FOUND。"""
    delete_dataset(db, dataset_id)
    return success({"deleted": dataset_id})
