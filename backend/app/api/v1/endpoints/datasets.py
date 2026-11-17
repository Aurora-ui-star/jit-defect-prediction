"""API-07：导入公开数据集（POST /api/v1/datasets/import）。"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.dataset import Dataset
from app.models.repository import Repository
from app.offline.datasets import available_specs, import_dataset
from app.services.dataset_upload import (
    dataset_match_stats,
    dataset_samples,
    dataset_stats,
    import_csv_samples,
)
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
            "rows_total": dataset.rows_total,
            "rows_invalid": dataset.rows_invalid,
            "rows_duplicate": dataset.rows_duplicate,
            "positives": dataset.positives,
            "quality_note": dataset.quality_note,
            "imported_at": dataset.imported_at.isoformat(),
        }
        for dataset in datasets
    ]
    return success({"total": len(items), "items": items})


@router.get("/datasets/available", summary="查询可导入的公开数据集")
def list_available_datasets(db: DbSession) -> dict:
    """返回已注册数据集的登记信息与文件就绪状态。

    前端据此在点击导入前提示「文件未就绪」，避免用户点完才看到失败。
    """
    imported = {dataset.dataset_key: dataset.id for dataset in db.scalars(select(Dataset))}
    items = [
        {
            "key": spec.key,
            "name": spec.name,
            "source_url": spec.source_url,
            "label_scheme": spec.label_scheme,
            "file_name": spec.data_path.name,
            "file_exists": spec.data_path.exists(),
            "imported": spec.key in imported,
            "dataset_id": imported.get(spec.key),
        }
        for spec in available_specs()
    ]
    return success({"total": len(items), "items": items})


@router.post("/datasets/import", summary="导入公开数据集")
def import_public_dataset(payload: ImportDatasetRequest, db: DbSession) -> dict:
    """导入受支持的公开数据集并登记其来源、标签体系与质量结论。"""
    dataset, report = import_dataset(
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
            "quality": {
                "rows": report.rows_total,
                "valid": report.sample_count,
                "invalid": report.dropped_invalid,
                "duplicates": report.dropped_duplicate,
                "positives": report.positives,
                "quality_note": report.quality_note(),
            },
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
    upload_format: Annotated[
        Literal["csv", "xlsx"], Query(alias="format", description="文件格式")
    ] = "csv",
) -> dict:
    """接收两列 CSV/XLSX（commit_hash、is_defect_introducing）并解析入库。

    请求体为原始文件内容。返回数据集登记信息与质量结论。
    """
    content = await request.body()
    if upload_format == "xlsx":
        from app.services.excel_io import xlsx_to_csv_text

        try:
            content = xlsx_to_csv_text(content).encode("utf-8")
        except Exception as exc:  # noqa: BLE001 - 损坏的工作簿统一转成可读错误
            raise ApiError(ErrorCode.DATASET_UPLOAD_INVALID, "无法读取 Excel 文件") from exc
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
    stats = dataset_stats(db, dataset_id)
    return success(
        {
            "total": total,
            "page": page,
            "size": size,
            "stats": stats,
            "items": [
                {
                    "commit_hash": item.commit_hash,
                    "is_defect_introducing": item.is_defect_introducing,
                    "defect_type": item.defect_type,
                    "source_project": item.source_project,
                    "committed_at": (item.committed_at.isoformat() if item.committed_at else None),
                    "features": item.features,
                }
                for item in items
            ],
        }
    )


@router.get("/datasets/{dataset_id}/stats", summary="查询数据集标签与项目分布")
def get_dataset_stats(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
) -> dict:
    """返回数据集的标签、缺陷类型与项目分布，供训练页选择项目范围。"""
    if db.get(Dataset, dataset_id) is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    return success(dataset_stats(db, dataset_id))


@router.get("/datasets/{dataset_id}/match", summary="数据集与仓库的提交匹配度")
def match_dataset(
    db: DbSession,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    repository_id: Annotated[int, Query(ge=1, description="目标仓库标识")],
) -> dict:
    """返回数据集样本与目标仓库提交的匹配数。

    只有匹配上的样本才能作为该仓库的训练标签；公开数据集跨项目导入时，
    这个数字通常远小于总样本数，页面需要提前说明。
    """
    if db.get(Dataset, dataset_id) is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    if db.get(Repository, repository_id) is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND)
    return success(dataset_match_stats(db, dataset_id, repository_id))


@router.delete("/datasets/{dataset_id}", summary="删除数据集登记")
def remove_dataset(
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    db: DbSession,
) -> dict:
    """删除数据集登记记录；不存在返回 DATASET_NOT_FOUND。"""
    delete_dataset(db, dataset_id)
    return success({"deleted": dataset_id})
