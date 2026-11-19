"""API-07：导入公开数据集（POST /api/v1/datasets/import）。"""

from __future__ import annotations

import io
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.dataset import Dataset
from app.offline.datasets import import_dataset
from app.services.dataset_analytics import (
    dataset_feature_distribution,
    dataset_label_stats,
    dataset_stats,
    export_dataset,
)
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
    labeled_only: Annotated[bool, Query()] = False,
) -> dict:
    """分页返回某上传数据集解析出的样本。"""
    if db.get(Dataset, dataset_id) is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    total, items = dataset_samples(db, dataset_id, page=page, size=size, labeled_only=labeled_only)
    return success(
        {
            "total": total,
            "page": page,
            "size": size,
            "items": [
                {
                    "commit_hash": item.commit_hash,
                    "label": item.is_defect_introducing,
                    "committed_at": (
                        None if item.committed_at is None else item.committed_at.isoformat()
                    ),
                    "features": item.features or {},
                }
                for item in items
            ],
        }
    )


@router.get("/datasets/{dataset_id}/sample-stats", summary="数据集样本统计")
def get_dataset_stats(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
) -> dict:
    """返回数据集的总数、已标注、缺陷数与正例率。"""
    return success(dataset_stats(db, dataset_id))


@router.get("/datasets/{dataset_id}/label-stats", summary="数据集按年标签统计")
def get_dataset_label_stats(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
) -> dict:
    """按提交时间统计每年的样本数与正例率。"""
    return success(dataset_label_stats(db, dataset_id))


@router.get("/datasets/{dataset_id}/feature-distribution", summary="数据集特征分布")
def get_dataset_feature_distribution(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    feature: Annotated[str, Query(min_length=1, description="14 维特征键")],
    bins: Annotated[int, Query(ge=2, le=50)] = 10,
) -> dict:
    """返回某特征在该数据集内的分桶分布。"""
    return success(dataset_feature_distribution(db, dataset_id, feature=feature, bins=bins))


@router.get(
    "/datasets/{dataset_id}/samples/export",
    summary="导出数据集样本（CSV）",
    response_class=StreamingResponse,
)
def export_dataset_samples(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
) -> StreamingResponse:
    """把数据集样本导出为 CSV 文件流。"""
    result = export_dataset(db, dataset_id)
    headers = {
        "Content-Disposition": f'attachment; filename="{result.filename}"',
        "X-Sample-Count": str(result.row_count),
    }
    return StreamingResponse(
        io.BytesIO(result.content.encode("utf-8")),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


@router.delete("/datasets/{dataset_id}", summary="删除数据集登记")
def remove_dataset(
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    db: DbSession,
) -> dict:
    """删除数据集登记记录；不存在返回 DATASET_NOT_FOUND。"""
    delete_dataset(db, dataset_id)
    return success({"deleted": dataset_id})
