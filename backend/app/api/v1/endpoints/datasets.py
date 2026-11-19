"""API-07：导入公开数据集（POST /api/v1/datasets/import）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.dataset import Dataset
from app.offline.builtin_datasets import builtin_specs
from app.offline.datasets import import_dataset
from app.services.dataset_upload import dataset_samples, import_csv_samples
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


@router.get("/datasets", summary="查询数据集列表")
def list_datasets(db: DbSession) -> dict:
    """按登记时间倒序返回已登记的数据集，供训练页选择标签来源。

    不分页：数据集是人工上传的，量级在个位数到几十；空库返回空列表而不是错误，
    否则训练页无法区分「还没有数据集」和「接口坏了」。
    """
    datasets = db.scalars(select(Dataset).order_by(Dataset.imported_at.desc(), Dataset.id.desc()))
    items = [
        {
            "id": dataset.id,
            "dataset_key": dataset.dataset_key,
            "name": dataset.name,
            "source_url": dataset.source_url,
            "label_scheme": dataset.label_scheme,
            "sample_count": dataset.sample_count,
            "quality_note": dataset.quality_note,
            "imported_at": dataset.imported_at.isoformat(),
        }
        for dataset in datasets
    ]
    return success({"total": len(items), "items": items})


@router.get("/datasets/available", summary="查询可导入的公开数据集")
def available_datasets(db: DbSession) -> dict:
    """列出内置公开数据集，并标记文件是否就绪、是否已经导入。

    前端据此渲染「公开数据集」导入面板，避免把未放置文件的注册项当成可选项。
    """
    imported = {dataset.dataset_key for dataset in db.scalars(select(Dataset))}
    items = [
        {
            "key": spec.key,
            "name": spec.name,
            "source_url": spec.source_url,
            "label_scheme": spec.label_scheme,
            "file_exists": spec.data_path.exists(),
            "imported": spec.key in imported,
        }
        for spec in builtin_specs()
    ]
    return success({"total": len(items), "items": items})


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


@router.post(
    "/datasets/upload",
    summary="上传 CSV 样本",
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset(
    request: Request,
    db: DbSession,
    name: Annotated[str, Query(min_length=1, max_length=200, description="数据集名称")],
    source: Annotated[str | None, Query(max_length=255, description="来源说明")] = None,
) -> dict:
    """接收两列 CSV（commit_hash、is_defect_introducing）并解析入库。

    请求体为 `text/csv` 原始内容。返回数据集登记信息与质量结论。
    """
    content = await request.body()
    dataset, report = import_csv_samples(db, name=name, source=source, content=content)
    return success(
        {
            "dataset": {
                "id": dataset.id,
                "dataset_key": dataset.dataset_key,
                "name": dataset.name,
                "source_url": dataset.source_url,
                "label_scheme": dataset.label_scheme,
                "sample_count": dataset.sample_count,
                "quality_note": dataset.quality_note,
            },
            "quality": report.as_dict(),
        }
    )


@router.get("/datasets/{dataset_id}/samples", summary="查询上传样本")
def list_dataset_samples(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 20,
) -> dict:
    """分页返回某上传数据集解析出的样本。"""
    if db.get(Dataset, dataset_id) is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    total, items = dataset_samples(db, dataset_id, page=page, size=size)
    return success(
        {
            "total": total,
            "page": page,
            "size": size,
            "items": [
                {
                    "commit_hash": item.commit_hash,
                    "is_defect_introducing": item.is_defect_introducing,
                }
                for item in items
            ],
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
