"""API-03 查询风险提交列表 / API-04 查询提交详情与风险解释（任务 7.3 / 7.4）。

见《产品设计文档》2.5 / 2.6，契约以 `frontend/src/api/types.ts` 为准。
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.repository import Repository
from app.services.prediction import (
    SORT_RISK_DESC,
    CommitDetail,
    RiskListItem,
    get_commit_detail,
    list_risk_predictions,
)
from app.services.risk_export import export_risk_list

router = APIRouter(tags=["predictions"])

DbSession = Annotated[Session, Depends(get_db)]

RiskLevelLiteral = Literal["HIGH", "MEDIUM", "LOW"]
SortLiteral = Literal["risk_desc", "time_desc"]


def _load_repository(db: Session, repository_id: int) -> Repository:
    """校验仓库存在；不存在抛 REPOSITORY_NOT_FOUND。

    必须先于「未就绪」判断：仓库 ID 打错时应提示「仓库不存在」，
    而不是含糊的「预测结果尚未生成」——后者会让调用方误以为仓库存在只是没算完。
    """
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return repository


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _list_item_payload(item: RiskListItem) -> dict:
    """把一条风险预测序列化为 API-03 列表项。"""
    commit = item.commit
    prediction = item.prediction
    return {
        "commit_hash": commit.commit_hash,
        "author": commit.author,
        "committed_at": _iso(commit.committed_at),
        "risk_probability": prediction.risk_probability,
        "risk_level": prediction.risk_level,
    }


@router.get("/repositories/{repository_id}/predictions", summary="查询风险提交列表")
def list_predictions(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1)],
    sort: Annotated[SortLiteral, Query()] = SORT_RISK_DESC,
    risk_level: Annotated[RiskLevelLiteral | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    """分页查询某仓库的风险提交列表（API-03）。

    默认按缺陷概率降序；支持按风险等级筛选、按概率或时间排序。
    仓库不存在返回 REPOSITORY_NOT_FOUND；
    该仓库在当前生效模型下无预测结果时返回 PREDICTION_NOT_READY。
    """
    _load_repository(db, repository_id)
    result = list_risk_predictions(
        db,
        repository_id,
        sort=sort,
        risk_level=risk_level,
        page=page,
        size=size,
    )
    return success(
        {
            "total": result.total,
            "page": result.page,
            "size": result.size,
            "model_run_id": result.model_run_id,
            "items": [_list_item_payload(item) for item in result.items],
        }
    )


@router.get(
    "/repositories/{repository_id}/predictions/export",
    summary="导出风险清单（CSV）",
    response_class=StreamingResponse,
)
def export_predictions(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1)],
    sort: Annotated[SortLiteral, Query()] = SORT_RISK_DESC,
    risk_level: Annotated[RiskLevelLiteral | None, Query()] = None,
) -> StreamingResponse:
    """按当前筛选条件导出风险清单 CSV（API-03 的导出形态）。

    筛选参数与列表接口同名同义，**行集与列表严格一致**；不分页。
    响应是 `text/csv` 文件流，不套 JSON 信封；失败仍走全局异常处理器的 JSON 信封。
    """
    repository = _load_repository(db, repository_id)
    result = export_risk_list(db, repository, sort=sort, risk_level=risk_level)

    payload = io.BytesIO(result.content.encode("utf-8"))
    headers = {
        "Content-Disposition": f'attachment; filename="{result.filename}"',
        # 行数放头里，前端可在下载后提示「已导出 N 条」而不必解析文件
        "X-Risk-Count": str(result.row_count),
    }
    return StreamingResponse(
        payload,
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


def _detail_payload(detail: CommitDetail) -> dict:
    """把提交详情序列化为 API-04 响应体。"""
    commit = detail.commit
    prediction = detail.prediction
    return {
        "commit_hash": commit.commit_hash,
        "risk_probability": prediction.risk_probability,
        "risk_level": prediction.risk_level,
        "features": detail.features,
        "top_factors": prediction.top_factors or [],
    }


@router.get("/commits/{commit_hash}", summary="查询提交详情与风险解释")
def get_commit(
    db: DbSession,
    commit_hash: Annotated[str, Path(min_length=1, max_length=40)],
    repository_id: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    """查询单次提交的 Kamei 14 维特征、缺陷概率与风险因素（API-04）。

    提交不存在返回 COMMIT_NOT_FOUND；有提交但无预测结果返回 PREDICTION_NOT_READY。
    提交哈希跨仓库可能重复，可用 `repository_id` 消歧。
    """
    detail = get_commit_detail(db, commit_hash, repository_id=repository_id)
    return success(_detail_payload(detail))


__all__ = ["RiskLevelLiteral", "SortLiteral", "router"]
