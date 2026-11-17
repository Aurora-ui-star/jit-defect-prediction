"""API-08：导出样本集 CSV（GET /api/v1/repositories/{id}/samples/export）。

响应是 `text/csv` 文件流，**不套 JSON 信封**（见本变更 proposal.md「Impact」）；
失败时仍走全局异常处理器返回 JSON 信封。
"""

from __future__ import annotations

import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.repository import Repository
from app.services.cleaning import (
    DEFAULT_FEATURE_SET,
    compute_stats,
    feature_distribution,
    run_cleaning,
)
from app.services.sample_browser import iso, list_samples
from app.services.sample_export import (
    FeatureNotReadyError,
    InvalidFeatureSetError,
    export_samples,
    parse_feature_set,
)

router = APIRouter(tags=["samples"])

DbSession = Annotated[Session, Depends(get_db)]


def _load_repository(db: Session, repository_id: int) -> Repository:
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return repository


@router.get("/repositories/{repository_id}/samples", summary="分页查询样本")
def list_sample_rows(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int | None, Query(ge=1)] = None,
    feature_set: Annotated[str | None, Query()] = None,
    labeled_only: Annotated[bool, Query()] = False,
) -> dict:
    """分页查看某仓库已算出特征的样本（数据集页）。"""
    repository = _load_repository(db, repository_id)
    settings = get_settings()
    page_size = settings.page_size_default if size is None else min(size, settings.page_size_max)

    if feature_set is not None:
        try:
            parse_feature_set(feature_set)
        except InvalidFeatureSetError as exc:
            raise ApiError(ErrorCode.INVALID_FEATURE_SET, str(exc)) from exc

    result = list_samples(
        db,
        repository,
        page=page,
        size=page_size,
        feature_set=feature_set,
        labeled_only=labeled_only,
    )
    return success(
        {
            "total": result.total,
            "page": result.page,
            "size": result.size,
            "items": [
                {
                    "commit_hash": row.commit.commit_hash,
                    "author": row.commit.author,
                    "committed_at": iso(row.commit.committed_at),
                    "label": row.commit.is_defect_introducing,
                    "defect_type": row.commit.defect_type,
                    "features": row.features(),
                }
                for row in result.items
            ],
        }
    )


@router.get("/repositories/{repository_id}/sample-stats", summary="样本统计")
def get_sample_stats(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    feature_set: Annotated[str | None, Query()] = None,
) -> dict:
    """返回四个统计数字 + 重复 / 缺失 / 冲突计数与最近清洗时间。"""
    repository = _load_repository(db, repository_id)

    if feature_set is not None:
        try:
            parse_feature_set(feature_set)
        except InvalidFeatureSetError as exc:
            raise ApiError(ErrorCode.INVALID_FEATURE_SET, str(exc)) from exc

    stats = compute_stats(db, repository, feature_set=feature_set or DEFAULT_FEATURE_SET)
    return success(
        {
            "total": stats["total"],
            "labeled": stats["labeled"],
            "defects": stats["defects"],
            "positive_rate": (
                None if stats["positive_rate"] is None else round(stats["positive_rate"], 4)
            ),
            "duplicates": stats["duplicates"],
            "missing": stats["missing"],
            "inconsistent": stats["inconsistent"],
            "last_cleaning_at": stats["last_cleaning_at"],
        }
    )


class CleanRequest(BaseModel):
    """清洗请求：只执行 steps 中列出的步骤。"""

    steps: list[str] = Field(min_length=1)


@router.post("/repositories/{repository_id}/clean", summary="执行数据清洗")
def clean_samples(
    payload: CleanRequest,
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """按所选步骤执行清洗并记录前后计数；步骤非法返回 CLEANING_OPTION_INVALID。"""
    repository = _load_repository(db, repository_id)
    run = run_cleaning(db, repository, payload.steps)
    return success(
        {
            "steps": run.steps,
            "before": run.before,
            "after": run.after,
            "normalization": run.normalization,
            "executed_at": run.executed_at.isoformat(),
        }
    )


@router.get("/repositories/{repository_id}/feature-distribution", summary="特征分布")
def get_feature_distribution(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    feature: Annotated[str, Query(min_length=1, description="14 维特征键")],
    stage: Annotated[Literal["before", "after"], Query()],
    bins: Annotated[int, Query(ge=2, le=50)] = 10,
) -> dict:
    """返回某特征清洗前 / 后的分桶分布；未清洗时 after 返回 available=false。"""
    repository = _load_repository(db, repository_id)
    result = feature_distribution(db, repository, feature=feature, stage=stage, bins=bins)
    return success(result)


@router.get(
    "/repositories/{repository_id}/samples/export",
    summary="导出样本集（CSV）",
    response_class=StreamingResponse,
)
def export_sample_set(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    feature_set: Annotated[
        str, Query(description="特征集类型：kamei14 或 kamei14+semantic")
    ] = "kamei14",
    export_format: Annotated[
        Literal["csv", "xlsx"], Query(alias="format", description="导出格式")
    ] = "csv",
) -> StreamingResponse:
    """按特征集类型导出样本集，返回可下载的 CSV / XLSX 文件流。"""
    try:
        feature_set_enum = parse_feature_set(feature_set)
    except InvalidFeatureSetError as exc:
        raise ApiError(ErrorCode.INVALID_FEATURE_SET, str(exc)) from exc

    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")

    try:
        result = export_samples(db, repository, feature_set_enum)
    except FeatureNotReadyError as exc:
        raise ApiError(ErrorCode.FEATURE_NOT_READY, str(exc)) from exc

    if export_format == "xlsx":
        from app.services.excel_io import csv_text_to_xlsx

        payload = io.BytesIO(csv_text_to_xlsx(result.content, sheet_title="样本集"))
        filename = result.filename.rsplit(".", 1)[0] + ".xlsx"
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        payload = io.BytesIO(result.content.encode("utf-8"))
        filename = result.filename
        media_type = "text/csv; charset=utf-8"
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Sample-Count": str(result.row_count),
    }
    return StreamingResponse(
        payload,
        media_type=media_type,
        headers=headers,
    )
