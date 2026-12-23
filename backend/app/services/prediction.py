"""风险预测的查询编排（任务 7.3 / 7.4）。

职责：
- API-03：按仓库 + 生效模型分页查询风险提交列表，支持按概率/时间排序、按风险等级筛选；
- API-04：查询单次提交的详情（14 维特征 + 缺陷概率 + top 风险因素）。

本层不直接访问数据库方言，只依赖仓储层；把「未就绪」「不存在」翻译为业务异常。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.core.feature_sets import KAMEI14, SEMANTIC, atomic_feature_sets
from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import CommitRepo, PredictionRepo
from app.repositories.feature_vector import FeatureVectorRepo
from app.services.model_scope import scope_of

#: 列表排序方式：按缺陷概率降序（默认）或按提交时间降序。
SORT_RISK_DESC = "risk_desc"
SORT_TIME_DESC = "time_desc"
VALID_SORTS = (SORT_RISK_DESC, SORT_TIME_DESC)


@dataclass(frozen=True)
class RiskListItem:
    """风险列表中的单条记录。"""

    commit: Commit
    prediction: Prediction


@dataclass(frozen=True)
class RiskListPage:
    """API-03 的分页结果。"""

    total: int
    page: int
    size: int
    model_run_id: int
    items: list[RiskListItem]
    #: `repo` 本仓库模型；`cross` 跨仓库模型；`global` 全局兜底模型
    model_scope: str = "repo"
    #: 产出预测的模型归属仓库；全局模型为 None
    model_source_repository_id: int | None = None


def _page_size(requested: int | None) -> int:
    """归一化分页大小：未指定用默认值，超过上限则截断。"""
    settings = get_settings()
    if requested is None:
        return settings.page_size_default
    return min(requested, settings.page_size_max)


@dataclass(frozen=True)
class ResolvedModel:
    """风险审查所使用的模型及其来源。"""

    model: ModelRun
    #: `repo` 本仓库模型；`cross` 其他仓库训练、但在本仓库产出过预测的模型；`global` 全局兜底模型
    scope: str

    @property
    def source_repository_id(self) -> int | None:
        """模型归属仓库；全局模型为 None。"""
        return self.model.repository_id


def resolve_review_model(session: Session, repository_id: int) -> ResolvedModel | None:
    """决定该仓库的风险审查用哪个模型，供列表/详情/趋势/分布/导出一致使用。

    优先级（见 openspec/changes/fix-review-model-follows-prediction/design.md）：

    1. **最近一次预测所用的模型**：用户在预测页选定模型并跑完后，该模型就是本仓库
       的审查模型，列表/详情/趋势/分布/导出都跟着它走（否则会出现「我明明选了 A，
       页面却显示 B」的割裂）；
    2. 没有任何预测时，退回本仓库显式启用的模型，再退回全局生效模型，只用于让
       调用方区分「有模型但还没预测」与「完全没有模型」；
    3. 都没有时返回 None，由调用方翻译成 ``PREDICTION_NOT_READY``。
    """
    from app.models.commit import Commit
    from app.models.prediction import Prediction

    latest = session.scalars(
        select(ModelRun)
        .join(Prediction, Prediction.model_run_id == ModelRun.id)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository_id)
        .where(ModelRun.deleted_at.is_(None))
        # 同一时刻写入的多行预测共用一个时间戳，再用 AUC、id 兜底保证结果稳定
        .order_by(Prediction.predicted_at.desc(), ModelRun.auc.desc(), ModelRun.id.desc())
        .limit(1)
    ).first()
    if latest is not None:
        # 仓库内模型按归属区分 repo / cross；repository_id 为空时用统一口径区分
        # 全局兜底模型（global）与公开数据集模型（dataset）。
        if latest.repository_id == repository_id:
            scope = "repo"
        elif latest.repository_id is None:
            scope = scope_of(latest)
        else:
            scope = "cross"
        return ResolvedModel(latest, scope)

    predicted_here = (
        select(Prediction.model_run_id)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository_id)
    )
    active = session.scalars(
        select(ModelRun)
        .where(ModelRun.repository_id == repository_id)
        .where(ModelRun.is_active.is_(True))
        .where(ModelRun.id.in_(predicted_here))
    ).first()
    if active is not None:
        return ResolvedModel(active, "repo")

    # A2：本仓库没有可用模型时回退到全局模型（构建时用全部仓库样本训练）
    from app.services.global_model import global_model

    repository = session.get(Repository, repository_id)
    fallback = global_model(
        session, owner_id=repository.owner_id if repository is not None else None
    )
    if fallback is None:
        return None
    return ResolvedModel(fallback, "global")


def model_for_repository(session: Session, repository_id: int) -> ModelRun | None:
    """（兼容旧调用）返回 :func:`resolve_review_model` 选出的模型记录。"""
    resolved = resolve_review_model(session, repository_id)
    return resolved.model if resolved is not None else None


def list_risk_predictions(
    session: Session,
    repository_id: int,
    *,
    sort: str = SORT_RISK_DESC,
    risk_level: str | None = None,
    page: int = 1,
    size: int | None = None,
) -> RiskListPage:
    """分页查询某仓库的风险提交列表（7.3）。

    - 依当前生效模型取预测；无生效模型或该模型下无预测 → PREDICTION_NOT_READY
    - 越界页码返回空 items 与正确 total，不报错
    """
    if sort not in VALID_SORTS:
        # 排序取值由接口层做枚举校验，这里兜底成默认值，避免静默出错。
        sort = SORT_RISK_DESC

    # 风险列表与趋势/分布/导出共用同一解析函数，避免各页面各挑一个模型
    resolved = resolve_review_model(session, repository_id)
    if resolved is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)
    model = resolved.model

    page_size = _page_size(size)
    page = max(page, 1)
    offset = (page - 1) * page_size

    prediction_repo = PredictionRepo(session)

    # 「未就绪」只在该仓库/模型下**完全没有任何预测**时成立；
    # 筛选条件无匹配应返回空列表 + total 0（见规格「筛选结果为空」场景）。
    if prediction_repo.count_by_repository(repository_id, model_run_id=model.id) == 0:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    total = prediction_repo.count_by_repository(
        repository_id, model_run_id=model.id, risk_level=risk_level
    )

    rows = prediction_repo.page_by_repository(
        repository_id,
        model_run_id=model.id,
        risk_level=risk_level,
        sort=sort,
        offset=offset,
        limit=page_size,
    )
    items = [RiskListItem(commit=commit, prediction=prediction) for prediction, commit in rows]
    return RiskListPage(
        total=total,
        page=page,
        size=page_size,
        model_run_id=model.id,
        items=items,
        model_scope=resolved.scope,
        model_source_repository_id=resolved.source_repository_id,
    )


@dataclass(frozen=True)
class CommitDetail:
    """API-04 的提交详情。"""

    commit: Commit
    prediction: Prediction
    features: dict[str, float]
    feature_set: str = "kamei14"
    semantic_vector: list[float] | None = None


def _feature_mapping(session: Session, commit: Commit) -> dict[str, float]:
    """取该提交的 Kamei 14 维特征，按字段名组织；缺失时返回空映射。"""
    vector = FeatureVectorRepo(session).get_by_commit(commit.id)
    if vector is None:
        return {}
    return {name: getattr(vector, name) for name in FEATURE_NAMES}


def _feature_payload(
    session: Session, commit: Commit, feature_set: str
) -> tuple[dict[str, float], list[float] | None]:
    """按模型的特征集返回特征证据：14 维映射与/或 768 维语义向量。"""
    atoms = atomic_feature_sets([feature_set])
    vector = FeatureVectorRepo(session).get_by_commit(commit.id)
    if vector is None:
        return ({}, None) if KAMEI14 not in atoms else (_feature_mapping(session, commit), None)
    features = {name: getattr(vector, name) for name in FEATURE_NAMES} if KAMEI14 in atoms else {}
    semantic = None
    if SEMANTIC in atoms and vector.semantic_vector:
        semantic = [float(value) for value in vector.semantic_vector]
    return features, semantic


def get_commit_detail(
    session: Session,
    commit_hash: str,
    *,
    repository_id: int | None = None,
) -> CommitDetail:
    """查询单次提交的详情与风险解释（7.4）。

    - 提交不存在 → COMMIT_NOT_FOUND
    - 提交存在但无预测结果 → PREDICTION_NOT_READY

    提交哈希在跨仓库时可能重复，`repository_id` 用于消歧；未指定时按哈希取最近一条。
    """
    commit = CommitRepo(session).get_by_hash_any_repository(
        commit_hash, repository_id=repository_id
    )
    if commit is None:
        raise ApiError(ErrorCode.COMMIT_NOT_FOUND)

    # 与风险列表保持一致：同一个解析函数决定审查模型；
    # 否则列表里看得到的提交，点进详情却报「预测尚未生成」
    resolved = resolve_review_model(session, commit.repository_id)
    if resolved is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)
    model = resolved.model

    prediction = PredictionRepo(session).get_by_commit_model(commit.id, model.id)
    if prediction is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    features, semantic_vector = _feature_payload(session, commit, model.feature_set)
    return CommitDetail(
        commit=commit,
        prediction=prediction,
        features=features,
        feature_set=model.feature_set,
        semantic_vector=semantic_vector,
    )


def list_by_repository(session: Session, repository_id: int) -> list[Prediction]:
    """（兼容旧调用）按缺陷概率降序返回某仓库的预测结果。"""
    return PredictionRepo(session).list_by_repository(repository_id)


__all__ = [
    "SORT_RISK_DESC",
    "SORT_TIME_DESC",
    "VALID_SORTS",
    "CommitDetail",
    "ResolvedModel",
    "RiskListItem",
    "RiskListPage",
    "get_commit_detail",
    "list_by_repository",
    "list_risk_predictions",
    "model_for_repository",
    "resolve_review_model",
]
