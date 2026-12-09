"""API-07：导入公开数据集（POST /api/v1/datasets/import）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.dataset import Dataset
from app.offline.datasets import import_dataset
from app.services.audit import record
from app.services.dataset_upload import (
    dataset_samples,
    import_csv_samples,
    validate_dataset_name,
)
from app.services.model_management import delete_dataset
from app.services.quotas import ensure_dataset_quota
from app.tenancy import is_builtin_dataset, scope_owner, visible_dataset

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
def list_datasets(db: DbSession, principal: PrincipalDep) -> dict:
    """按登记时间倒序返回「本人上传 + 内置」的数据集。

    不分页：数据集是人工上传的，量级在个位数到几十；空库返回空列表而不是错误，
    否则训练页无法区分「还没有数据集」和「接口坏了」。
    """
    stmt = select(Dataset)
    owner = scope_owner(principal)
    if owner is not None:
        stmt = stmt.where(or_(Dataset.owner_id == owner, Dataset.owner_id.is_(None)))
    datasets = db.scalars(stmt.order_by(Dataset.imported_at.desc(), Dataset.id.desc()))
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
def import_public_dataset(
    payload: ImportDatasetRequest, db: DbSession, principal: PrincipalDep
) -> dict:
    """导入受支持的公开数据集并登记其来源、标签体系与质量结论。"""
    ensure_dataset_quota(db, principal.user_id)
    dataset = import_dataset(
        db,
        payload.dataset_key,
        name=validate_dataset_name(payload.name) if payload.name else None,
        source_url=payload.source_url,
        label_scheme=payload.label_scheme,
        clean=payload.clean,
        owner_id=principal.user_id,
    )
    record(
        db,
        owner_id=principal.user_id,
        action="dataset.import",
        target_type="dataset",
        target_id=dataset.id,
        detail={"dataset_key": dataset.dataset_key, "sample_count": dataset.sample_count},
    )
    db.commit()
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
    principal: PrincipalDep,
    name: Annotated[str, Query(min_length=1, max_length=200, description="数据集名称")],
    source: Annotated[str | None, Query(max_length=255, description="来源说明")] = None,
) -> dict:
    """接收两列 CSV（commit_hash、is_defect_introducing）并解析入库。

    请求体为 `text/csv` 原始内容。返回数据集登记信息与质量结论。
    """
    name = validate_dataset_name(name, require_csv=True)
    content = await request.body()
    ensure_dataset_quota(db, principal.user_id)
    dataset, report = import_csv_samples(
        db, name=name, source=source, content=content, owner_id=principal.user_id
    )
    record(
        db,
        owner_id=principal.user_id,
        action="dataset.upload",
        target_type="dataset",
        target_id=dataset.id,
        detail={"name": name, "sample_count": dataset.sample_count},
    )
    db.commit()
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
    principal: PrincipalDep,
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 20,
) -> dict:
    """分页返回某上传数据集解析出的样本。"""
    visible_dataset(db, principal, dataset_id)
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
                    # 上传 CSV 自带作者/提交时间/14 维特征时回填，旧样本为 null
                    "author": item.author,
                    "committed_at": (
                        item.committed_at.isoformat() if item.committed_at is not None else None
                    ),
                    "features": item.features or {},
                }
                for item in items
            ],
        }
    )


@router.delete("/datasets/{dataset_id}", summary="删除数据集登记")
def remove_dataset(
    dataset_id: Annotated[int, Path(ge=1, description="数据集标识")],
    db: DbSession,
    principal: PrincipalDep,
) -> dict:
    """删除本人上传的数据集；内置数据集不可删，别人的数据集按不存在处理。"""
    dataset = visible_dataset(db, principal, dataset_id)
    owner = scope_owner(principal)
    if owner is not None and dataset.owner_id != owner and is_builtin_dataset(dataset):
        raise ApiError(ErrorCode.FORBIDDEN, "内置数据集不可删除")
    if owner is not None and dataset.owner_id not in (None, owner):
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    delete_dataset(db, dataset_id)
    record(
        db,
        owner_id=principal.user_id,
        action="dataset.delete",
        target_type="dataset",
        target_id=dataset_id,
        detail={"dataset_key": dataset.dataset_key},
    )
    db.commit()
    return success({"deleted": dataset_id})
