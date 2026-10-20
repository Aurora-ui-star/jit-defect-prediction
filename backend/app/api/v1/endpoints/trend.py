"""API-05 查询缺陷引入趋势。

按仓库按月返回提交量、缺陷引入比例与高风险提交量，供前端趋势看板绘图。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.repository import Repository
from app.services.trend import DEFAULT_MONTHS, MAX_MONTHS, build_trend

router = APIRouter(tags=["trend"])

DbSession = Annotated[Session, Depends(get_db)]


def _load_repository(db: Session, repository_id: int) -> Repository:
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return repository


@router.get("/repositories/{repository_id}/trend", summary="查询缺陷引入趋势")
def get_trend(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    months: Annotated[int, Query(ge=1, le=MAX_MONTHS, description="观察月数")] = DEFAULT_MONTHS,
) -> dict:
    repository = _load_repository(db, repository_id)
    summary = build_trend(db, repository, months=months)

    return success(
        {
            "repository_id": repository.id,
            "months": months,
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
