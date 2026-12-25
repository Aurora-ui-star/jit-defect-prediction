"""API-03 查询风险提交列表 / API-04 查询提交详情与风险解释（任务 7.3 / 7.4）。

见《产品设计文档》2.5 / 2.6，契约以 `frontend/src/api/types.ts` 为准。
"""

from __future__ import annotations

import io
import logging
import threading
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Path, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.api.v1.serializers import iso_utc
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import SessionLocal, get_db
from app.models.commit import Commit
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun, ModelType
from app.models.prediction import Prediction, RiskLevel
from app.offline.artifact import load_model
from app.offline.explain import (
    AttributionMethod,
    explain,
    has_raw_semantic_dimensions,
)
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN
from app.offline.pipeline import (
    DEFAULT_MODELS_DIR,
    HISTORY_STEPS,
    history_windows,
    input_feature_names,
)
from app.offline.samples import Sample
from app.repositories import CommitRepo, PredictionRepo
from app.repositories.feature_vector import FeatureVectorRepo
from app.services.fix_suggestions import DISCLAIMER as FIX_SUGGESTION_DISCLAIMER
from app.services.fix_suggestions import generate_fix_suggestions
from app.services.localization import NOTE as LOCALIZATION_NOTE
from app.services.localization import localize
from app.services.prediction import (
    SORT_RISK_DESC,
    CommitDetail,
    RiskListItem,
    get_commit_detail,
    list_risk_predictions,
    resolve_review_model,
)
from app.services.prediction_run import run_prediction
from app.services.prediction_upload import predict_from_csv
from app.services.risk_export import export_risk_list
from app.tenancy import owned_model, owned_repository, scope_owner

router = APIRouter(tags=["predictions"])

DbSession = Annotated[Session, Depends(get_db)]

RiskLevelLiteral = Literal["HIGH", "MEDIUM", "LOW"]
SortLiteral = Literal["risk_desc", "time_desc"]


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
    principal: PrincipalDep,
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
    owned_repository(db, principal, repository_id)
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
            "model_source_repository_id": result.model_source_repository_id,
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
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1)],
    sort: Annotated[SortLiteral, Query()] = SORT_RISK_DESC,
    risk_level: Annotated[RiskLevelLiteral | None, Query()] = None,
) -> StreamingResponse:
    """按当前筛选条件导出风险清单 CSV，行集与风险列表一致（导出不分页）。

    响应是 `text/csv` 文件流，不套 JSON 信封；失败时仍返回 JSON 错误信封。
    筛选结果为空时返回表头完整的空 CSV。
    """
    repository = owned_repository(db, principal, repository_id)
    result = export_risk_list(db, repository, sort=sort, risk_level=risk_level)

    payload = io.BytesIO(result.content.encode("utf-8"))
    headers = {
        "Content-Disposition": f'attachment; filename="{result.filename}"',
        "X-Risk-Count": str(result.row_count),
        "X-Model-Run-Id": "" if result.model_run_id is None else str(result.model_run_id),
        "X-Model-Scope": result.model_scope or "",
    }
    return StreamingResponse(
        payload,
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


logger = logging.getLogger(__name__)

AttributionMethodLiteral = Literal["shap", "lime"]
"""接口可选的 XAI 方法；用 `Literal` 约束，非法值由 FastAPI 直接返回 422。"""

BACKGROUND_SAMPLES = 30
"""归因背景样本上限：取该仓库最近的其它提交，用来估计「相对什么而言的贡献」。"""


def _detail_payload(
    detail: CommitDetail,
    factors: list[dict[str, Any]],
    attribution_note: str | None = None,
) -> dict:
    """把提交详情序列化为 API-04 响应体（含修复建议，任务 7.14）。"""
    commit = detail.commit
    prediction = detail.prediction

    # 修复建议只针对已判为高风险的提交（规格「查看高风险提交的修复建议」）。
    # 依据的是本次请求所选 XAI 方法的归因结果，避免图形与建议来自两套口径。
    if prediction.risk_level == RiskLevel.HIGH.value:
        outcome = generate_fix_suggestions(factors, commit=commit, features=detail.features)
        suggestions, suggestion_note = outcome.suggestions, outcome.note
        disclaimer = outcome.disclaimer
    else:
        suggestions, suggestion_note = [], "该提交未被判为高风险，不生成修复建议"
        disclaimer = FIX_SUGGESTION_DISCLAIMER

    return {
        "commit_hash": commit.commit_hash,
        # 提交元信息：详情页展示作者 / 提交时间 / 改动规模（与风险列表同源，取自同一 commit 行）
        "author": commit.author,
        "committed_at": iso_utc(commit.committed_at),
        "lines_added": commit.lines_added,
        "lines_deleted": commit.lines_deleted,
        "files_changed": commit.files_changed,
        # 详情与列表必须指向同一个审查模型，否则同一提交在两处显示的概率会不一致
        "model_run_id": prediction.model_run_id,
        "risk_probability": prediction.risk_probability,
        "risk_level": prediction.risk_level,
        "features": detail.features,
        "feature_set": detail.feature_set,
        "semantic_vector": detail.semantic_vector,
        "top_factors": factors,
        # 归因不可用时给出明确原因，前端可据此显示「该模型不支持归因」而不是空数据
        "attribution_available": bool(factors),
        "attribution_note": attribution_note,
        "fix_suggestions": suggestions,
        "fix_suggestion_note": suggestion_note,
        "fix_suggestion_disclaimer": disclaimer,
    }


#: 需要前 K 个提交历史序列的模型；SHAP/LIME 只喂当前特征会缺 history，无法归因
_SEQUENCE_MODEL_TYPES = {
    ModelType.LSTM.value,
    ModelType.CNN.value,
    ModelType.TRANSFORMER.value,
}


class AttributionUnsupported(Exception):
    """模型类型不支持当前归因方式：明确跳过，不刷异常栈。"""


def _cached_attributions(prediction: Prediction) -> dict[str, list[dict[str, Any]]]:
    """读取按方法缓存的归因结果，并把旧版 ``top_factors`` 视为 SHAP 缓存。

    旧缓存若仍是「逐维语义」口径（含 ``s583`` 这类列名），判定为过期、不采用，
    由 :func:`_compute_attribution` 重算覆盖。
    """
    cached = {
        str(method): list(items)
        for method, items in (prediction.attributions or {}).items()
        if isinstance(items, list)
    }
    legacy = prediction.top_factors
    if legacy and not has_raw_semantic_dimensions(legacy):
        cached.setdefault(AttributionMethod.SHAP.value, list(legacy))
    return cached


def _feature_names_for(run: ModelRun, vector) -> list[str]:
    """按模型的特征集决定输入列序；语义特征集缺语义向量时给出可诊断的原因。"""
    semantic_dim = len(vector.semantic_vector or [])
    if (
        run.feature_set
        in {
            FeatureSet.SEMANTIC.value,
            FeatureSet.KAMEI14_SEMANTIC.value,
        }
        and semantic_dim == 0
    ):
        raise ValueError("生效模型使用语义特征集，但该提交没有语义向量")
    return input_feature_names(run.feature_set, semantic_dim)


def _attribution_row(names: list[str], vector) -> list[float]:
    """按列序从特征向量取一行输入：专家列取列值，语义列取向量对应维度。"""
    row: list[float] = []
    for name in names:
        column = FEATURE_TO_COLUMN.get(name)
        if column is not None:
            row.append(float(getattr(vector, column)))
        else:
            row.append(float(vector.semantic_vector[int(name[1:])]))
    return row


def _history_window_for_commit(
    db: Session,
    run: ModelRun,
    commit: Commit,
) -> list[float] | None:
    """按模型特征集取当前提交之前的历史窗口（与训练和批量预测口径一致）。"""
    repo = FeatureVectorRepo(db)
    samples: list[Sample] = []
    include_superset = run.feature_set == FeatureSet.KAMEI14.value
    for vector, item in repo.list_by_repository(
        commit.repository_id,
        feature_set=run.feature_set,
        include_superset=include_superset,
    ):
        values: dict[str, float] = {}
        for name, column in FEATURE_TO_COLUMN.items():
            value = getattr(vector, column)
            if value is None:
                break
            values[name] = float(value)
        else:
            samples.append(
                Sample(
                    commit_hash=item.commit_hash,
                    committed_at=item.committed_at,
                    features=values,
                    label=bool(item.is_defect_introducing),
                )
            )
        if item.id == commit.id:
            return history_windows(samples).get(commit.commit_hash)
    return None


def _compute_attribution(
    db: Session,
    prediction: Prediction,
    commit: Commit,
    method: str,
) -> list[dict[str, Any]]:
    """按指定方法计算归因；失败原因抛给调用方记录日志，不在此处吞掉。"""
    run = db.get(ModelRun, prediction.model_run_id)
    if run is None:
        raise ValueError(f"预测结果引用的模型 {prediction.model_run_id} 不存在")
    artifact = DEFAULT_MODELS_DIR / f"{run.id}.pkl"
    if not artifact.exists():
        raise FileNotFoundError(f"模型产物缺失：{artifact}")

    repo = FeatureVectorRepo(db)
    current = repo.get_by_commit(commit.id)
    if current is None:
        raise ValueError(f"提交 {commit.commit_hash[:8]} 缺少特征向量")

    names = _feature_names_for(run, current)

    def row_of(vector) -> list[float]:
        return _attribution_row(names, vector)

    background: list[list[float]] = []
    wants_semantic = run.feature_set in {
        FeatureSet.SEMANTIC.value,
        FeatureSet.KAMEI14_SEMANTIC.value,
    }
    for item in repo.list_by_repository(commit.repository_id):
        if len(background) >= BACKGROUND_SAMPLES:
            break
        # list_by_repository 返回 (FeatureVector, Commit) 元组
        vector = item[0] if isinstance(item, tuple) else item
        if vector.commit_id == commit.id:
            continue
        # 语义模型只能拿带语义向量的背景，否则 SHAP/LIME 维度对不齐
        if wants_semantic and not vector.semantic_vector:
            continue
        background.append(row_of(vector))
    if not background:
        raise ValueError("背景样本为空：该仓库除本条提交外没有其它特征向量")

    history: list[float] | None = None
    if run.model_type in _SEQUENCE_MODEL_TYPES:
        history = _history_window_for_commit(db, run, commit)
        if history is None:
            history = [0.0] * (HISTORY_STEPS * len(ALL_FEATURES))

    model = load_model(artifact)
    return explain(
        model,
        row_of(current),
        background,
        feature_names=names,
        method=method,
        nsamples=256,
        history=history,
    )


_WARM_LOCK = threading.Lock()
_WARMING: set[int] = set()


def _warm_attribution(prediction_id: int, commit_hash: str, method: str) -> None:
    """后台补算归因并写回缓存；失败只记日志，不影响任何响应。"""
    try:
        with SessionLocal() as session:
            prediction = session.get(Prediction, prediction_id)
            if prediction is None:
                return
            commit = session.get(Commit, prediction.commit_id)
            if commit is None:
                return
            factors = _compute_attribution(session, prediction, commit, method)
            cached = _cached_attributions(prediction)
            prediction.attributions = {**cached, method: factors}
            if method == AttributionMethod.SHAP.value:
                prediction.top_factors = factors
            session.commit()
    except Exception:  # noqa: BLE001 - 后台补算失败不影响主流程
        logger.warning("后台补算 %s 归因失败：%s", commit_hash[:8], method, exc_info=True)
    finally:
        with _WARM_LOCK:
            _WARMING.discard(prediction_id)


def _ensure_attribution(
    db: Session,
    prediction: Prediction,
    commit: Commit,
    method: str,
) -> tuple[list[dict[str, Any]], str | None]:
    """首次以某种方法查看详情时补算归因并按方法缓存；失败不影响详情返回。

    返回 ``(factors, note)``：模型类型不支持（如序列模型）时 note 给出明确原因，
    前端可区分「没有归因数据」与「该模型不支持归因」。

    不在批量预测时算：782 维上每条 1~2 秒，2000 条要一小时。改成按需计算后
    「点开哪个算哪个」，算完写回 ``prediction.attributions``，下次直接读。

    失败时记录带堆栈的告警（而非静默返回）——否则「产物缺失 / 列数不匹配 /
    背景样本为空」在行为上完全等价，排查时无从下手。
    """
    cached = _cached_attributions(prediction)
    if method in cached:
        factors = cached[method]
        if method == AttributionMethod.SHAP and prediction.top_factors != factors:
            prediction.top_factors = factors
            db.commit()
        return factors, None

    # SHAP 已随预测结果落库（prediction.top_factors）。命中缓存前先用它保证详情页
    # 300ms 级返回，同时后台补算完整归因写回缓存，下次直接读缓存。
    if (
        method == AttributionMethod.SHAP
        and prediction.top_factors
        # 旧口径（逐维语义 s583）不能走快速路径，否则会把过期结果当缓存返回
        and not has_raw_semantic_dimensions(prediction.top_factors)
    ):
        with _WARM_LOCK:
            if prediction.id not in _WARMING:
                _WARMING.add(prediction.id)
                threading.Thread(
                    target=_warm_attribution,
                    args=(prediction.id, commit.commit_hash, method),
                    daemon=True,
                    name=f"warm-attribution-{prediction.id}",
                ).start()
        return list(prediction.top_factors), None

    try:
        factors = _compute_attribution(db, prediction, commit, method)
    except AttributionUnsupported as exc:
        logger.info(
            "提交 %s 的 %s 归因跳过：%s",
            commit.commit_hash[:8],
            method,
            exc,
        )
        return [], str(exc)
    except Exception:  # noqa: BLE001 - 归因是增强信息，失败不应拖垮详情页
        logger.warning(
            "提交 %s 的 %s 归因计算失败，详情响应将不含风险因素",
            commit.commit_hash[:8],
            method,
            exc_info=True,
        )
        return [], "归因计算失败，暂无可用的风险因素"

    prediction.attributions = {**cached, method: factors}
    if method == AttributionMethod.SHAP:
        prediction.top_factors = factors
    db.commit()
    return factors, None


@router.get("/commits/{commit_hash}", summary="查询提交详情与风险解释")
def get_commit(
    db: DbSession,
    principal: PrincipalDep,
    commit_hash: Annotated[str, Path(min_length=1, max_length=40)],
    repository_id: Annotated[int | None, Query(ge=1)] = None,
    method: Annotated[AttributionMethodLiteral, Query()] = AttributionMethod.SHAP.value,
) -> dict:
    """查询单次提交的 Kamei 14 维特征、缺陷概率与风险因素（API-04）。

    提交不存在返回 COMMIT_NOT_FOUND；有提交但无预测结果返回 PREDICTION_NOT_READY。
    提交哈希跨仓库可能重复，可用 `repository_id` 消歧。
    `method` 选择 XAI 方法（`shap` 默认 / `lime`），两种结果结构一致。
    """
    detail = get_commit_detail(db, commit_hash, repository_id=repository_id)
    owned_repository(db, principal, detail.commit.repository_id)
    # 详情页首次查看时补算归因（按需计算 + 按方法落库缓存）
    factors, attribution_note = _ensure_attribution(db, detail.prediction, detail.commit, method)
    return success(_detail_payload(detail, factors, attribution_note))


@router.get("/commits/{commit_hash}/localization", summary="查询可疑代码行定位")
def get_commit_localization(
    db: DbSession,
    principal: PrincipalDep,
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
    owned_repository(db, principal, commit.repository_id)

    resolved = resolve_review_model(db, commit.repository_id)
    if resolved is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)
    model = resolved.model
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
                    "reason": item.reason,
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
def run_prediction_endpoint(
    payload: RunPredictionRequest, db: DbSession, principal: PrincipalDep
) -> dict:
    """用某个模型预测自己的仓库；特征集不匹配返回 FEATURE_SET_MISMATCH。"""
    owned_repository(db, principal, payload.repository_id)
    owned_model(db, principal, payload.model_run_id)
    return success(
        run_prediction(
            db,
            model_run_id=payload.model_run_id,
            repository_id=payload.repository_id,
        )
    )


@router.post("/predictions/upload", summary="用 CSV 提交清单预测")
async def predict_upload_endpoint(
    db: DbSession,
    principal: PrincipalDep,
    file: Annotated[UploadFile, File(description="CSV：commit_hash + Kamei 14 维特征")],
    model_run_id: Annotated[int, Form(ge=1, description="模型标识")],
) -> dict:
    """用 CSV 里的提交与 14 维特征做预测，不写入数据库。

    只支持 Kamei 14 维特征的模型；语义特征无法从 CSV 提供，返回 FEATURE_SET_MISMATCH。
    """
    owned_model(db, principal, model_run_id)
    content = await file.read()
    return success(
        predict_from_csv(
            db,
            model_run_id=model_run_id,
            content=content,
            owner_id=scope_owner(principal),
        )
    )


__all__ = ["AttributionMethodLiteral", "RiskLevelLiteral", "SortLiteral", "router"]
