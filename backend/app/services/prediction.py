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
from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.repositories import CommitRepo, ModelRunRepo, PredictionRepo
from app.repositories.feature_vector import FeatureVectorRepo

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
    #: `repo` = 本仓库自己训练的模型；`global` = 跨仓库全局兜底模型（A2）
    model_scope: str = "repo"


def _page_size(requested: int | None) -> int:
    """归一化分页大小：未指定用默认值，超过上限则截断。"""
    settings = get_settings()
    if requested is None:
        return settings.page_size_default
    return min(requested, settings.page_size_max)


def model_for_repository(session: Session, repository_id: int) -> ModelRun | None:
    """返回该仓库自己效果最好（AUC 最高）、且**已经产出预测**的模型记录。

    只看名称里的仓库 ID（模型名形如 ``dnn-4-2``），避免串用别的仓库的模型；
    同时要求该模型确实有预测行——刚重训完还没预测的模型不能拿来查列表。
    """
    from app.models.commit import Commit
    from app.models.prediction import Prediction

    stmt = (
        select(Prediction.model_run_id)
        .join(ModelRun, ModelRun.id == Prediction.model_run_id)
        .join(Commit, Commit.id == Prediction.commit_id)
        .where(Commit.repository_id == repository_id)
        .where(
            (ModelRun.repository_id == repository_id) | (ModelRun.name.like(f"%-{repository_id}-%"))
        )
        # 取本仓库**效果最好**的模型（AUC 降序）：训练顺序固定为 cnn→dnn→lstm→…，
        # 按 id 取会拿到最后训练的那个（往往不是最优）
        .order_by(ModelRun.auc.desc(), Prediction.model_run_id.desc())
    )
    model_id = session.scalars(stmt).first()
    if model_id is not None:
        return session.get(ModelRun, model_id)

    # A2：本仓库没有可用模型时回退到全局模型（构建时用全部仓库样本训练）
    from app.services.global_model import global_model

    return global_model(session)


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

    # 风险列表用「该仓库自己最新训练的模型」，避免串用别的仓库的模型；
    # 没有本仓库模型时退回全局生效模型
    model = model_for_repository(session, repository_id) or ModelRunRepo(session).get_active()
    if model is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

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
        model_scope="repo" if model.repository_id == repository_id else "global",
    )


@dataclass(frozen=True)
class CommitDetail:
    """API-04 的提交详情。"""

    commit: Commit
    prediction: Prediction
    features: dict[str, float]


def _feature_mapping(session: Session, commit: Commit) -> dict[str, float]:
    """取该提交的 Kamei 14 维特征，按字段名组织；缺失时返回空映射。"""
    vector = FeatureVectorRepo(session).get_by_commit(commit.id)
    if vector is None:
        return {}
    return {name: getattr(vector, name) for name in FEATURE_NAMES}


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

    # 与风险列表保持一致：用本仓库自己的模型，而不是全局生效模型；
    # 否则列表里看得到的提交，点进详情却报「预测尚未生成」
    model = model_for_repository(session, commit.repository_id)
    if model is None:
        model = ModelRunRepo(session).get_active()
    if model is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    prediction = PredictionRepo(session).get_by_commit_model(commit.id, model.id)
    if prediction is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    return CommitDetail(
        commit=commit,
        prediction=prediction,
        features=_feature_mapping(session, commit),
    )


def list_by_repository(session: Session, repository_id: int) -> list[Prediction]:
    """（兼容旧调用）按缺陷概率降序返回某仓库的预测结果。"""
    return PredictionRepo(session).list_by_repository(repository_id)


__all__ = [
    "SORT_RISK_DESC",
    "SORT_TIME_DESC",
    "VALID_SORTS",
    "CommitDetail",
    "RiskListItem",
    "RiskListPage",
    "get_commit_detail",
    "list_by_repository",
    "list_risk_predictions",
]
