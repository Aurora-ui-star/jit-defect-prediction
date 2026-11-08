"""API-03 查询风险提交列表 / API-04 查询提交详情与风险解释（任务 7.3 / 7.4）。

见《产品设计文档》2.5 / 2.6，契约以 `frontend/src/api/types.ts` 为准。
"""

from __future__ import annotations

import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.serializers import iso_utc
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository
from app.offline.artifact import load_model
from app.offline.explain import explain
from app.offline.features import FEATURE_TO_COLUMN
from app.offline.pipeline import DEFAULT_MODELS_DIR, input_feature_names
from app.repositories import CommitRepo, ModelRunRepo, PredictionRepo
from app.repositories.feature_vector import FeatureVectorRepo
from app.services.fix_suggestions import DISCLAIMER as FIX_SUGGESTION_DISCLAIMER
from app.services.fix_suggestions import build_fix_suggestions
from app.services.localization import NOTE as LOCALIZATION_NOTE
from app.services.localization import localize
from app.services.prediction import (
    SORT_RISK_DESC,
    CommitDetail,
    RiskListItem,
    get_commit_detail,
    list_risk_predictions,
    model_for_repository,
)
from app.services.prediction_run import run_prediction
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


def _list_item_payload(item: RiskListItem) -> dict:
    """把一条风险预测序列化为 API-03 列表项。"""
    commit = item.commit
    prediction = item.prediction
    return {
        "commit_hash": commit.commit_hash,
        "author": commit.author,
        "committed_at": iso_utc(commit.committed_at),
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
            "model_scope": result.model_scope,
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
    """按当前筛选条件导出风险清单 CSV，行集与风险列表一致（导出不分页）。

    响应是 `text/csv` 文件流，不套 JSON 信封；失败时仍返回 JSON 错误信封。
    筛选结果为空时返回表头完整的空 CSV。
    """
    repository = _load_repository(db, repository_id)
    result = export_risk_list(db, repository, sort=sort, risk_level=risk_level)

    payload = io.BytesIO(result.content.encode("utf-8"))
    headers = {
        "Content-Disposition": f'attachment; filename="{result.filename}"',
        "X-Risk-Count": str(result.row_count),
    }
    return StreamingResponse(
        payload,
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


def _detail_payload(detail: CommitDetail) -> dict:
    """把提交详情序列化为 API-04 响应体（含修复建议，任务 7.14）。"""
    commit = detail.commit
    prediction = detail.prediction

    # 修复建议只针对已判为高风险的提交（规格「查看高风险提交的修复建议」）。
    if prediction.risk_level == RiskLevel.HIGH.value:
        suggestions, suggestion_note = build_fix_suggestions(prediction.top_factors)
    else:
        suggestions, suggestion_note = [], "该提交未被判为高风险，不生成修复建议"

    return {
        "commit_hash": commit.commit_hash,
        "risk_probability": prediction.risk_probability,
        "risk_level": prediction.risk_level,
        "features": detail.features,
        "top_factors": prediction.top_factors or [],
        "fix_suggestions": suggestions,
        "fix_suggestion_note": suggestion_note,
        "fix_suggestion_disclaimer": FIX_SUGGESTION_DISCLAIMER,
    }


def _ensure_attribution(db: Session, prediction: Prediction, commit: Commit) -> None:
    """首次查看详情时补算 SHAP 归因并落库；任何失败都不影响详情返回。

    不在批量预测时算：782 维上每条 1~2 秒，2000 条要一小时。改成按需计算后
    「点开哪个算哪个」，算完写回 ``prediction.top_factors``，下次直接读。
    """
    if prediction.top_factors:
        return
    run = db.get(ModelRun, prediction.model_run_id)
    if run is None:
        return
    artifact = DEFAULT_MODELS_DIR / f"{run.id}.pkl"
    if not artifact.exists():
        return
    repo = FeatureVectorRepo(db)
    current = repo.get_by_commit(commit.id)
    if current is None or current.semantic_vector is None:
        return

    semantic_dim = len(current.semantic_vector)
    names = input_feature_names(run.feature_set, semantic_dim)

    def row_of(vector) -> list[float]:
        values = [float(getattr(vector, column)) for column in FEATURE_TO_COLUMN.values()]
        values.extend(float(value) for value in (vector.semantic_vector or []))
        return values[: len(names)]

    try:
        model = load_model(artifact)
        background = []
        for item in repo.list_by_repository(commit.repository_id):
            if len(background) >= 30:
                break
            # list_by_repository 返回 (FeatureVector, Commit) 元组
            vector = item[0] if isinstance(item, tuple) else item
            if vector.commit_id == commit.id:
                continue
            background.append(row_of(vector))
        factors = explain(model, row_of(current), background, feature_names=names, nsamples=256)
    except Exception:  # noqa: BLE001 - 归因是增强信息，失败不应拖垮详情页
        return
    prediction.top_factors = factors
    db.commit()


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
    # 详情页首次查看时补算 SHAP 归因（按需计算 + 落库缓存）
    _ensure_attribution(db, detail.prediction, detail.commit)
    return success(_detail_payload(detail))


@router.get("/commits/{commit_hash}/localization", summary="查询可疑代码行定位")
def get_commit_localization(
    db: DbSession,
    commit_hash: Annotated[str, Path(min_length=1, max_length=40)],
    repository_id: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    """返回该提交变更行按可疑度排序的定位结果（API-09）。

    只覆盖 `commit.changed_lines` 中记录的新增行，不臆造行号；缺少归因数据或
    变更行记录时返回 `available=false` 与原因，不给出无依据的评分。
    提交不存在返回 COMMIT_NOT_FOUND；无预测结果返回 PREDICTION_NOT_READY。
    """
    commit = CommitRepo(db).get_by_hash_any_repository(commit_hash, repository_id=repository_id)
    if commit is None:
        raise ApiError(ErrorCode.COMMIT_NOT_FOUND)

    model = model_for_repository(db, commit.repository_id) or ModelRunRepo(db).get_active()
    if model is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)
    prediction = PredictionRepo(db).get_by_commit_model(commit.id, model.id)
    if prediction is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    result = localize(commit, prediction)
    return success(
        {
            "commit_hash": commit.commit_hash,
            "available": result.available,
            "note": LOCALIZATION_NOTE,
            "reason": result.reason,
            "lines": [
                {
                    "file": item.file,
                    "line": item.line,
                    "score": item.score,
                    "level": item.level,
                }
                for item in result.lines
            ],
        }
    )


class RunPredictionRequest(BaseModel):
    """A6：用指定模型预测指定仓库。"""

    model_run_id: int = Field(ge=1)
    repository_id: int = Field(ge=1)


@router.post("/predictions/run", summary="跨仓库预测")
def run_prediction_endpoint(payload: RunPredictionRequest, db: DbSession) -> dict:
    """用某个模型预测任意仓库；特征集不匹配返回 FEATURE_SET_MISMATCH。"""
    return success(
        run_prediction(
            db,
            model_run_id=payload.model_run_id,
            repository_id=payload.repository_id,
        )
    )


__all__ = ["RiskLevelLiteral", "SortLiteral", "router"]
