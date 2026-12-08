"""API-05 查询缺陷引入趋势。

按仓库按**月**或**周**返回提交量、缺陷引入比例与高风险提交量。
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.errors import success
from app.db.session import get_db
from app.models.repository import Repository
from app.services.trend import (
    DEFAULT_MONTHS,
    DEFAULT_WEEKS,
    GRANULARITY_MONTH,
    GRANULARITY_WEEK,
    MAX_MONTHS,
    MAX_WEEKS,
    build_trend,
)
from app.tenancy import owned_repository

router = APIRouter(tags=["trend"])

DbSession = Annotated[Session, Depends(get_db)]
GranularityLiteral = Literal["month", "week"]


def _load_repository(
    db: Session, repository_id: int, principal: PrincipalDep | None = None
) -> Repository:
    return owned_repository(db, principal, repository_id)


@router.get("/repositories/{repository_id}/trend", summary="查询缺陷引入趋势")
def get_trend(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    granularity: Annotated[GranularityLiteral, Query(description="时间粒度：月 / 周")] = (
        GRANULARITY_MONTH
    ),
    months: Annotated[int, Query(ge=1, le=MAX_MONTHS, description="按月时的观察期数")] = (
        DEFAULT_MONTHS
    ),
    weeks: Annotated[int, Query(ge=1, le=MAX_WEEKS, description="按周时的观察期数")] = (
        DEFAULT_WEEKS
    ),
) -> dict:
    """按时间粒度聚合缺陷引入趋势（API-05）。

    `months` 与 `weeks` 分别控制对应粒度的窗口；响应保留 `months` 作为
    旧客户端兼容字段，新增 `granularity` 与 `window`。
    """
    repository = _load_repository(db, repository_id, principal)
    window = weeks if granularity == GRANULARITY_WEEK else months
    summary = build_trend(
        db,
        repository,
        months=window,
        granularity=granularity,
    )

    return success(
        {
            "repository_id": repository.id,
            "granularity": granularity,
            "window": window,
            "months": window,
            "model_run_id": summary.model_run_id,
            "model_scope": summary.model_scope,
            "points": [
                {
                    "period": point.period,
                    "commits": point.commits,
                    "defect_commits": point.defect_commits,
                    "defect_rate": round(point.defect_rate, 4),
                    "high_risk_commits": point.high_risk_commits,
                }
                for point in summary.points
            ],
            "summary": {
                "total_commits": summary.total_commits,
                "defect_commits": summary.defect_commits,
                "defect_rate": round(summary.defect_rate, 4),
                "high_risk_commits": summary.high_risk_commits,
                "high_risk_share": round(summary.high_risk_share, 4),
                "defect_rate_delta": (
                    None
                    if summary.defect_rate_delta is None
                    else round(summary.defect_rate_delta, 4)
                ),
            },
        }
    )
