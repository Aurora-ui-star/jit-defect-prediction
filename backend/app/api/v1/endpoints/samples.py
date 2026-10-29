"""API-08：导出样本集 CSV（GET /api/v1/repositories/{id}/samples/export）。

响应是 `text/csv` 文件流，**不套 JSON 信封**（见本变更 proposal.md「Impact」）；
失败时仍走全局异常处理器返回 JSON 信封。
"""

from __future__ import annotations

import io
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.db.session import get_db
from app.models.repository import Repository
from app.services.sample_export import (
    FeatureNotReadyError,
    InvalidFeatureSetError,
    export_samples,
    parse_feature_set,
)

router = APIRouter(tags=["samples"])

DbSession = Annotated[Session, Depends(get_db)]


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
) -> StreamingResponse:
    """按特征集类型导出样本集，返回可下载的 CSV 文件流。"""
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

    payload = io.BytesIO(result.content.encode("utf-8"))
    headers = {
        "Content-Disposition": f'attachment; filename="{result.filename}"',
        "X-Sample-Count": str(result.row_count),
    }
    return StreamingResponse(
        payload,
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )
