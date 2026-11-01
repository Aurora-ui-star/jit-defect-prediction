"""风险预测的查询编排（任务 7.3 / 7.4）。

职责：
- API-03：按仓库 + 生效模型分页查询风险提交列表，支持按概率/时间排序、按风险等级筛选；
- API-04：查询单次提交的详情（14 维特征 + 缺陷概率 + top 风险因素）。

本层不直接访问数据库方言，只依赖仓储层；把「未就绪」「不存在」翻译为业务异常。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES
from app.models.prediction import Prediction
from app.repositories import CommitRepo, ModelRunRepo, PredictionRepo
from app.repositories.feature_vector import FeatureVectorRepo
from app.services.trend import GRANULARITY_MONTH, period_bounds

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


def _page_size(requested: int | None) -> int:
    """归一化分页大小：未指定用默认值，超过上限则截断。"""
    settings = get_settings()
    if requested is None:
        return settings.page_size_default
    return min(requested, settings.page_size_max)


def list_risk_predictions(
    session: Session,
    repository_id: int,
    *,
    sort: str = SORT_RISK_DESC,
    risk_level: str | None = None,
    modules: Sequence[str] | None = None,
    periods: Sequence[str] | None = None,
    granularity: str = GRANULARITY_MONTH,
    page: int = 1,
    size: int | None = None,
) -> RiskListPage:
    """分页查询某仓库的风险提交列表（7.3 / 7.18）。

    - 依当前生效模型取预测；无生效模型或该模型下无预测 → PREDICTION_NOT_READY
    - 越界页码返回空 items 与正确 total，不报错

    可选筛选（来自趋势图的下钻，也可在筛选控件里手选）：
    - `modules`：只保留触及**任一**给定模块的提交（多个取并集）
    - `periods` + `granularity`：一组时间桶标识（`2026-05` / `2026-W18`），
      每个都换算成半开区间，命中任一即可（多个取并集）

    两个维度之间是交集。多选必须是并集：用户在控件里多勾一个值，
    预期是「看到更多」，若按交集处理会直接得到空结果。
    """
    if sort not in VALID_SORTS:
        # 排序取值由接口层做枚举校验，这里兜底成默认值，避免静默出错。
        sort = SORT_RISK_DESC

    # 时间桶 → 半开区间列表。放在取模型之前：非法参数应尽早报错，
    # 而不是先查完数据库再告诉用户「时间格式不对」。
    # 逐个解析：任何一个写错都要报 400，不能让其余合法的值「默默生效」——
    # 否则用户会看到一个数量对不上的列表，却不知道是哪个桶被丢掉了。
    parsed_periods: list[tuple[datetime, datetime]] = []
    for key in periods or ():
        try:
            parsed_periods.append(period_bounds(key, granularity))
        except ValueError as exc:
            raise ApiError(ErrorCode.PERIOD_INVALID, str(exc)) from exc

    model = ModelRunRepo(session).get_active()
    if model is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    page_size = _page_size(size)
    page = max(page, 1)
    offset = (page - 1) * page_size

    prediction_repo = PredictionRepo(session)

    # ⚠️ 「未就绪」只在该仓库/模型下**完全没有任何预测**时成立，所以这次
    # 计数**刻意不带任何筛选条件**。若把筛选条件带上，那么「筛出 0 条」
    # 会被误判成「还没有预测结果」，前端就会提示去跑分析——而实际情况是
    # 用户筛得太窄。规格「筛选结果为空」要求返回空列表 + total 0。
    if prediction_repo.count_by_repository(repository_id, model_run_id=model.id) == 0:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    # 总数与当页数据必须用同一组筛选条件，否则会出现「共 325 条却翻不到第 2 页」
    filters = {
        "risk_level": risk_level,
        "modules": modules,
        "periods": parsed_periods,
    }
    total = prediction_repo.count_by_repository(repository_id, model_run_id=model.id, **filters)

    rows = prediction_repo.page_by_repository(
        repository_id,
        model_run_id=model.id,
        sort=sort,
        offset=offset,
        limit=page_size,
        **filters,
    )
    items = [RiskListItem(commit=commit, prediction=prediction) for prediction, commit in rows]
    return RiskListPage(
        total=total,
        page=page,
        size=page_size,
        model_run_id=model.id,
        items=items,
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
