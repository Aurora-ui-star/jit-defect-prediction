"""API-01 创建仓库分析任务 / API-02 查询仓库列表（任务 7.1 / 7.2）。

见《产品设计文档》2.3 / 2.4。
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.prediction import RiskLevel
from app.models.repository import Repository, TaskStatus
from app.repositories import PredictionRepo
from app.services.repository import commit_count, list_repositories, register_repository

router = APIRouter(tags=["repositories"])

DbSession = Annotated[Session, Depends(get_db)]

TaskStatusLiteral = Literal["QUEUED", "RUNNING", "DONE", "FAILED"]


class CreateRepositoryRequest(BaseModel):
    """API-01 请求体（见《产品设计文档》2.3）。

    这里刻意不加 `min_length`：长度/格式校验统一由 `validate_url` 负责，
    保证空串、空白串等所有非法地址都返回 INVALID_URL，
    而不是被 Pydantic 提前拦成 422（两种错误码会让前端分支判断变复杂）。
    """

    url: str = Field(max_length=255)
    max_commits: int | None = Field(default=None)


def _repository_payload(repo: Repository, *, commits: int = 0, high_risk_commits: int = 0) -> dict:
    """把仓库实体序列化为 API 响应体。

    `commits` 与 `high_risk_commits` 不是 repository 表的列，由调用方统计后传入，
    供仓库列表展示解析规模与高风险规模。
    """
    return {
        "id": repo.id,
        "url": repo.url,
        "default_branch": repo.default_branch,
        "max_commits": repo.max_commits,
        "status": repo.status,
        "commits": commits,
        "high_risk_commits": high_risk_commits,
        "created_at": _iso(repo.created_at),
        "last_analyzed_at": _iso(repo.last_analyzed_at),
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@router.post(
    "/repositories",
    summary="创建仓库分析任务",
    status_code=status.HTTP_201_CREATED,
)
def create_repository(payload: CreateRepositoryRequest, db: DbSession) -> dict:
    """接入一个公开 Git 仓库并发起离线分析任务（API-01）。

    校验地址与提交数上限；已接入的仓库复用既有记录并重新排队。
    """
    result = register_repository(db, payload.url, max_commits=payload.max_commits)
    return success(_repository_payload(result.repository))


@router.get("/repositories", summary="查询仓库列表")
def list_repository(
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int | None, Query(ge=1)] = None,
    status_filter: Annotated[TaskStatusLiteral | None, Query(alias="status")] = None,
) -> dict:
    """按创建时间倒序分页返回仓库列表，可按任务状态过滤（API-02）。"""
    settings = get_settings()
    page_size = settings.page_size_default if size is None else min(size, settings.page_size_max)
    items, total = list_repositories(db, page=page, size=size, status=status_filter)
    predictions = PredictionRepo(db)
    return success(
        {
            "total": total,
            "page": page,
            "size": page_size,
            "items": [
                _repository_payload(
                    repo,
                    commits=commit_count(db, repo.id),
                    high_risk_commits=predictions.count_by_risk_level(
                        repo.id, RiskLevel.HIGH.value
                    ),
                )
                for repo in items
            ],
        }
    )


@router.get("/repositories/{repository_id}", summary="查询仓库详情")
def get_repository(
    db: DbSession,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """按仓库标识返回单个仓库的状态、解析进度与统计（仓库详情）。

    字段与 API-02 列表项完全一致，前端详情页可直接复用同一套渲染逻辑；
    仓库不存在返回 REPOSITORY_NOT_FOUND。
    """
    repository = db.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")

    predictions = PredictionRepo(db)
    return success(
        _repository_payload(
            repository,
            commits=commit_count(db, repository.id),
            high_risk_commits=predictions.count_by_risk_level(repository.id, RiskLevel.HIGH.value),
        )
    )


__all__ = [
    "CreateRepositoryRequest",
    "TaskStatus",
    "router",
]
