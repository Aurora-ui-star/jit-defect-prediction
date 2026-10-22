"""API-03 查询风险提交列表 / API-04 查询提交详情与风险解释（任务 7.3 / 7.4）。

见《产品设计文档》2.5 / 2.6，契约以 `frontend/src/api/types.ts` 为准。
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.errors import success
from app.db.session import get_db
from app.services.prediction import (
    SORT_RISK_DESC,
    CommitDetail,
    RiskListItem,
    get_commit_detail,
    list_risk_predictions,
)

router = APIRouter(tags=["predictions"])

DbSession = Annotated[Session, Depends(get_db)]

RiskLevelLiteral = Literal["HIGH", "MEDIUM", "LOW"]
SortLiteral = Literal["risk_desc", "time_desc"]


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
    该仓库在当前生效模型下无预测结果时返回 PREDICTION_NOT_READY。
    """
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


def _detail_payload(detail: CommitDetail) -> dict:
    """把提交详情序列化为 API-04 响应体。

    除了 14 维特征与风险因素，还返回提交元数据（作者 / 提交时间 / 改动规模），
    对应功能说明第 12 项「展示改动规模、涉及文件、作者、提交时间等提交信息」。
    """
    commit = detail.commit
    prediction = detail.prediction
    return {
        "commit_hash": commit.commit_hash,
        "author": commit.author,
        "committed_at": _iso(commit.committed_at),
        "lines_added": commit.lines_added,
        "lines_deleted": commit.lines_deleted,
        "files_changed": commit.files_changed,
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
