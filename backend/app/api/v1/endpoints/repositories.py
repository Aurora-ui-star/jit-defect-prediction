"""API-01 创建仓库分析任务 / API-02 查询仓库列表（任务 7.1 / 7.2）。

见《产品设计文档》2.3 / 2.4。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.api.v1.serializers import iso_utc
from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.feature_vector import FeatureSet
from app.models.prediction import RiskLevel
from app.models.repository import Repository, TaskStatus
from app.repositories import PredictionRepo
from app.services.audit import record
from app.services.model_management import delete_repository
from app.services.prediction import resolve_review_model
from app.services.repository import (
    commit_count,
    labeled_commit_count,
    list_repositories,
    register_repository,
)
from app.services.thresholds import apply_global_threshold, current_threshold, threshold_for
from app.tenancy import owned_repository

router = APIRouter(tags=["repositories"])

DbSession = Annotated[Session, Depends(get_db)]

TaskStatusLiteral = Literal["QUEUED", "RUNNING", "DONE", "FAILED", "CANCELED"]


class CreateRepositoryRequest(BaseModel):
    """API-01 请求体（见《产品设计文档》2.3）。

    这里刻意不加 `min_length`：长度/格式校验统一由 `validate_url` 负责，
    保证空串、空白串等所有非法地址都返回 INVALID_URL，
    而不是被 Pydantic 提前拦成 422（两种错误码会让前端分支判断变复杂）。
    """

    url: str = Field(max_length=255)
    # 与《产品设计文档》一致：上限 10000 条（前端输入框同样限制在 100~10000）
    max_commits: int | None = Field(default=None)
    #: 接入时选定的特征集，可多选；不传按 kamei14（老客户端与老数据都落到这一档）
    feature_sets: list[str] | None = Field(default=None)
    #: 跳过 SZZ 缺陷标注；不传时新建仓库默认 False、已有仓库保留原设置
    skip_labeling: bool | None = Field(default=None)


def _normalize_feature_sets(values: list[str] | None) -> list[str] | None:
    """校验并规范化用户勾选的特征集。

    - 不传（None）→ 返回 None：新建仓库用默认 kamei14，复用已有仓库保留原设置
    - 空列表 → [kamei14]（老客户端显式提交空选择时的兜底）
    - 去重并保持用户勾选的顺序，方便回显时顺序稳定
    - 出现未知取值直接报错，而不是静默丢掉：用户勾了三档结果只生效两档，
      比报错更难查
    """
    if values is None:
        return None
    known = {item.value for item in FeatureSet}
    if not values:
        return [FeatureSet.KAMEI14.value]
    deduped = list(dict.fromkeys(value for value in values if value))
    unknown = [value for value in deduped if value not in known]
    if unknown:
        raise ApiError(
            ErrorCode.TRAIN_CONFIG_INVALID,
            "未知特征集：" + "、".join(unknown),
        )
    return deduped or [FeatureSet.KAMEI14.value]


def _repository_payload(
    repo: Repository,
    *,
    commits: int = 0,
    high_risk_commits: int = 0,
    labeled_commits: int = 0,
) -> dict:
    """把仓库实体序列化为 API 响应体。

    `commits` 与 `high_risk_commits` 不是 repository 表的列，由调用方统计后传入，
    供仓库列表展示解析规模与高风险规模。

    进度相关字段（`stage` / `progress_*`）对应规格
    「返回每个仓库的任务状态与解析进度」的要求：
    - `stage` 只在 RUNNING 时有意义，终态为 null
    - `progress_percent` 在总量未知时为 null，前端应显示不确定进度条
    - `progress_updated_at` 是心跳，前端可用「多久没更新」判断是否卡住
    """
    threshold = threshold_for(repo)
    task_status = repo.status
    total = repo.progress_total
    percent = None
    if task_status == TaskStatus.DONE.value:
        # 完成态直接给 100：老数据可能没有 total，不能让它们显示成 0%
        percent = 100.0
    elif task_status == TaskStatus.RUNNING.value:
        percent = _progress_percent(repo.progress_done, total)

    return {
        "id": repo.id,
        "sequence_no": repo.sequence_no,
        "url": repo.url,
        "default_branch": repo.default_branch,
        "max_commits": repo.max_commits,
        "feature_sets": list(repo.feature_sets or []),
        "threshold": threshold,
        "skip_labeling": bool(repo.skip_labeling),
        "status": task_status,
        "commits": commits,
        "labeled_commits": labeled_commits,
        "high_risk_commits": high_risk_commits,
        "created_at": iso_utc(repo.created_at),
        "last_analyzed_at": iso_utc(repo.last_analyzed_at),
        "stage": repo.stage if task_status == TaskStatus.RUNNING.value else None,
        "progress_done": repo.progress_done,
        "progress_total": total,
        "progress_percent": percent,
        "progress_updated_at": iso_utc(repo.progress_updated_at),
    }


def _progress_percent(done: int, total: int | None) -> float | None:
    """进度百分比（0~100，保留一位小数）。

    总量未知（克隆阶段）或为 0 时返回 None —— 前端据此显示"不确定进度"，
    而不是把 0/0 当成 0%。DONE 状态即使 total 为空也按 100 处理，
    由调用方在 status==DONE 时直接给 100。
    """
    if not total or total <= 0:
        return None
    return round(min(done / total, 1.0) * 100, 1)


@router.post(
    "/repositories",
    summary="创建仓库分析任务",
    status_code=status.HTTP_201_CREATED,
)
def create_repository(
    payload: CreateRepositoryRequest, db: DbSession, principal: PrincipalDep
) -> dict:
    """接入一个公开 Git 仓库并发起离线分析任务（API-01）。

    校验地址与提交数上限；已接入的仓库复用既有记录并重新排队。
    """
    # 与《产品设计文档》一致：上限 10000 条，校验放在业务层以返回 400（而非 Pydantic 的 422）
    if payload.max_commits is not None and not 1 <= payload.max_commits <= 10000:
        raise ApiError(ErrorCode.MAX_COMMITS_OUT_OF_RANGE, "max_commits 需在 1~10000 之间")
    feature_sets = _normalize_feature_sets(payload.feature_sets)
    result = register_repository(
        db,
        payload.url,
        max_commits=payload.max_commits,
        owner_id=principal.user_id,
        skip_labeling=payload.skip_labeling,
        feature_sets=feature_sets,
    )
    if result.repository.owner_id is None:
        result.repository.owner_id = principal.user_id
    # 新仓库沿用当前全局阈值，避免新接入的仓库悄悄退回 0.5
    if result.repository.defect_threshold is None:
        result.repository.defect_threshold = current_threshold(db, principal.user_id)
    record(
        db,
        owner_id=principal.user_id,
        action="repository.create",
        target_type="repository",
        target_id=result.repository.id,
        detail={"url": payload.url},
    )
    db.commit()
    return success(_repository_payload(result.repository))


@router.get("/repositories", summary="查询仓库列表")
def list_repository(
    db: DbSession,
    principal: PrincipalDep,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int | None, Query(ge=1)] = None,
    status_filter: Annotated[TaskStatusLiteral | None, Query(alias="status")] = None,
) -> dict:
    """按创建时间倒序分页返回仓库列表，可按任务状态过滤（API-02）。"""
    settings = get_settings()
    page_size = settings.page_size_default if size is None else min(size, settings.page_size_max)
    items, total = list_repositories(
        db, page=page, size=size, status=status_filter, owner_id=principal.user_id
    )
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
                    labeled_commits=labeled_commit_count(db, repo.id),
                    high_risk_commits=predictions.count_by_risk_level(
                        repo.id,
                        RiskLevel.HIGH.value,
                        model_run_id=(
                            resolved.model.id
                            if (resolved := resolve_review_model(db, repo.id)) is not None
                            else None
                        ),
                    ),
                )
                for repo in items
            ],
        }
    )


@router.get("/repositories/{repository_id}", summary="查询仓库详情")
def get_repository(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """按仓库标识返回单个仓库的状态、解析进度与统计（仓库详情）。

    字段与 API-02 列表项完全一致，前端详情页可直接复用同一套渲染逻辑；
    仓库不存在返回 REPOSITORY_NOT_FOUND。
    """
    repository = owned_repository(db, principal, repository_id)

    predictions = PredictionRepo(db)
    resolved = resolve_review_model(db, repository.id)
    return success(
        _repository_payload(
            repository,
            commits=commit_count(db, repository.id),
            labeled_commits=labeled_commit_count(db, repository.id),
            # 与风险列表同一模型：否则仓库卡片上的「有缺陷数」与列表总数对不上
            high_risk_commits=predictions.count_by_risk_level(
                repository.id,
                RiskLevel.HIGH.value,
                model_run_id=resolved.model.id if resolved is not None else None,
            ),
        )
    )


@router.post("/repositories/{repository_id}/cancel", summary="取消分析任务")
def cancel_repository_analysis(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """取消排队中/运行中的分析任务，保留已入库的提交。

    已经是终态（DONE / FAILED / CANCELED）时幂等返回当前状态，不报错；
    worker 在每个阶段开始前检查状态，遇到 CANCELED 会保留已完成的数据并退出。
    """
    repository = owned_repository(db, principal, repository_id)

    kept_commits = commit_count(db, repository.id)
    if repository.status in {TaskStatus.QUEUED.value, TaskStatus.RUNNING.value}:
        repository.status = TaskStatus.CANCELED.value
        repository.stage = None
        repository.progress_updated_at = datetime.now(UTC).replace(tzinfo=None)
        db.commit()
    return success(
        {
            "repository_id": repository.id,
            "status": repository.status,
            "kept_commits": kept_commits,
        }
    )


@router.delete("/repositories/{repository_id}", summary="删除仓库")
def remove_repository(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """删除仓库及其提交、特征、预测与模型产物（级联清理）。"""
    owned_repository(db, principal, repository_id)
    model_ids = delete_repository(db, repository_id)
    record(
        db,
        owner_id=principal.user_id,
        action="repository.delete",
        target_type="repository",
        target_id=repository_id,
        detail={"deleted_models": len(model_ids)},
    )
    db.commit()
    return success({"deleted": repository_id, "deleted_models": model_ids})


class ThresholdRequest(BaseModel):
    """仓库级缺陷阈值：取值 (0, 1)，概率大于等于该值判为有缺陷。"""

    threshold: float


@router.put("/repositories/{repository_id}/threshold", summary="配置缺陷阈值")
def update_threshold(
    payload: ThresholdRequest,
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """配置缺陷阈值：写入该账号的所有仓库，并重算其存量预测的风险等级（二分类）。"""
    repository = owned_repository(db, principal, repository_id)
    # 范围校验放在业务层：Pydantic 的 gt/lt 会返回 422，前端需要统一的 THRESHOLD_INVALID
    if not 0 < payload.threshold < 1:
        raise ApiError(ErrorCode.THRESHOLD_INVALID, "阈值需满足 0 < threshold < 1")

    repositories, regraded = apply_global_threshold(
        db, payload.threshold, owner_id=principal.user_id
    )
    record(
        db,
        owner_id=principal.user_id,
        action="threshold.update",
        target_type="repository",
        target_id=repository.id,
        detail={"threshold": payload.threshold, "regraded": regraded},
    )
    db.commit()
    # 模型指标不落库：`GET /models` 会按仓库当前阈值读时重算（C8）
    return success(
        {
            "repository_id": repository.id,
            "threshold": payload.threshold,
            "repositories": repositories,
            "regraded": regraded,
        }
    )


@router.put("/me/threshold", summary="配置缺陷阈值（无需仓库）")
def update_account_threshold(
    payload: ThresholdRequest, db: DbSession, principal: PrincipalDep
) -> dict:
    """配置账号级缺陷阈值（U27）：没有仓库也能保存，新建首个仓库时继承。

    阈值写入 `user_setting` 的 `defect_threshold` 键；账号已有仓库时同步写入
    全部仓库并重算存量预测的风险等级，与 `PUT /repositories/{id}/threshold` 同效。
    """
    if not 0 < payload.threshold < 1:
        raise ApiError(ErrorCode.THRESHOLD_INVALID, "阈值需满足 0 < threshold < 1")

    repositories, regraded = apply_global_threshold(
        db, payload.threshold, owner_id=principal.user_id
    )
    record(
        db,
        owner_id=principal.user_id,
        action="threshold.update",
        target_type="user",
        target_id=principal.user_id,
        detail={"threshold": payload.threshold, "regraded": regraded},
    )
    db.commit()
    return success(
        {
            "threshold": payload.threshold,
            "repositories": repositories,
            "regraded": regraded,
        }
    )


__all__ = [
    "CreateRepositoryRequest",
    "TaskStatus",
    "router",
]
