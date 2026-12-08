"""B4 SZZ 标注溯源与标签分布。

- `GET /commits/{hash}/szz`：某提交由哪些修复提交回溯而来；
- `GET /repositories/{id}/label-stats`：按年 / 月统计正例数与正例率。

契约见 `openspec/changes/add-dataset-console/design.md`「接口契约」。
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.repositories import CommitRepo
from app.tenancy import owned_repository

router = APIRouter(tags=["szz"])

DbSession = Annotated[Session, Depends(get_db)]

Granularity = Literal["year", "month"]


@router.get("/commits/{commit_hash}/szz", summary="查询 SZZ 标注溯源")
def get_szz_trace(
    db: DbSession,
    principal: PrincipalDep,
    commit_hash: Annotated[str, Path(min_length=1, max_length=40)],
    repository_id: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    """返回该提交的缺陷标签、缺陷类型与回溯到它的修复提交链路。"""
    commit = CommitRepo(db).get_by_hash_any_repository(commit_hash, repository_id=repository_id)
    if commit is None:
        raise ApiError(ErrorCode.COMMIT_NOT_FOUND)

    return success(
        {
            "commit_hash": commit.commit_hash,
            "labeled": commit.is_defect_introducing is not None,
            "is_defect_introducing": commit.is_defect_introducing,
            "defect_type": commit.defect_type,
            "fix_commits": commit.szz_fix_commits or [],
        }
    )


@router.get("/repositories/{repository_id}/label-stats", summary="标签分布统计")
def get_label_stats(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
    granularity: Annotated[Granularity, Query()] = "year",
) -> dict:
    """按年或按月返回提交总数、已标注数、缺陷数与正例率。"""
    repository = owned_repository(db, principal, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")

    commits = CommitRepo(db).list_by_repository(repository.id)
    buckets: dict[str, dict[str, int]] = {}
    for commit in commits:
        period = commit.committed_at.strftime("%Y" if granularity == "year" else "%Y-%m")
        entry = buckets.setdefault(period, {"total": 0, "labeled": 0, "defects": 0})
        entry["total"] += 1
        if commit.is_defect_introducing is not None:
            entry["labeled"] += 1
            if commit.is_defect_introducing:
                entry["defects"] += 1

    return success(
        {
            "granularity": granularity,
            "buckets": [
                {
                    "period": period,
                    "total": entry["total"],
                    "labeled": entry["labeled"],
                    "defects": entry["defects"],
                    "positive_rate": (
                        None if entry["labeled"] == 0 else entry["defects"] / entry["labeled"]
                    ),
                }
                for period, entry in sorted(buckets.items())
            ],
        }
    )


__all__ = ["router"]
