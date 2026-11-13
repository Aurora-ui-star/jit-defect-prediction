"""缺陷引入趋势聚合（API-05）。

按**月**或**周**汇总某仓库的提交量、缺陷引入量与高风险提交量，供趋势看板展示。

**为什么在应用层聚合**：仓库提交数受 `max_commits` 上限约束（默认 2000、最大 10000），
量级很小；而按月/周聚合在不同数据库上写法不同（SQLite 用 `strftime`、MySQL 用
`date_format`），为跨库兼容去拼方言不划算。这里只取必要列再在内存里分桶。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository

if TYPE_CHECKING:
    from app.services.prediction import ResolvedModel

GRANULARITY_MONTH = "month"
GRANULARITY_WEEK = "week"
VALID_GRANULARITIES = (GRANULARITY_MONTH, GRANULARITY_WEEK)

#: 默认观察期数与上限（月 / 周）
DEFAULT_MONTHS = 12
MAX_MONTHS = 36
DEFAULT_WEEKS = 12
MAX_WEEKS = 52


@dataclass
class TrendPoint:
    """一个时间桶的汇总。"""

    period: str
    commits: int = 0
    defect_commits: int = 0
    high_risk_commits: int = 0

    @property
    def defect_rate(self) -> float:
        """缺陷引入比例；当期无提交时为 0，避免除零。"""
        return self.defect_commits / self.commits if self.commits else 0.0


@dataclass
class TrendSummary:
    """整个观察窗口的汇总。"""

    points: list[TrendPoint] = field(default_factory=list)
    total_commits: int = 0
    defect_commits: int = 0
    high_risk_commits: int = 0
    #: 产出「有缺陷」判定的模型；无模型时为 None
    model_run_id: int | None = None
    #: `repo` / `cross` / `global`，与风险列表同源
    model_scope: str | None = None

    @property
    def defect_rate(self) -> float:
        return self.defect_commits / self.total_commits if self.total_commits else 0.0

    @property
    def high_risk_share(self) -> float:
        return self.high_risk_commits / self.total_commits if self.total_commits else 0.0

    @property
    def defect_rate_delta(self) -> float | None:
        """最后一个时间桶相对前一个的缺陷引入比例变化；不足两期时返回 None。"""
        if len(self.points) < 2:
            return None
        return self.points[-1].defect_rate - self.points[-2].defect_rate


def period_start(value: datetime, granularity: str) -> date:
    """返回时间点所属桶的第一天；周桶按 ISO 周取周一。"""
    if granularity == GRANULARITY_WEEK:
        iso = value.isocalendar()
        return date.fromisocalendar(iso.year, iso.week, 1)
    return date(value.year, value.month, 1)


def period_key(start: date, granularity: str) -> str:
    """时间桶标识：`2026-05`（月）或 `2026-W18`（周）。"""
    if granularity == GRANULARITY_WEEK:
        iso = start.isocalendar()
        return f"{iso.year:04d}-W{iso.week:02d}"
    return f"{start.year:04d}-{start.month:02d}"


def shift_period(start: date, steps: int, granularity: str) -> date:
    """把时间桶起点平移 steps 个桶。"""
    if granularity == GRANULARITY_WEEK:
        return start + timedelta(weeks=steps)
    total = start.year * 12 + (start.month - 1) + steps
    year, month = divmod(total, 12)
    return date(year, month + 1, 1)


def _high_risk_commit_ids(
    session: Session, repository_id: int
) -> tuple[set[int], ResolvedModel | None]:
    """返回 ``(审查模型判为有缺陷的提交 ID, 审查模型解析结果)``。

    与 API-03 共用 :func:`app.services.prediction.resolve_review_model`。若把历史
    模型的预测也计入，同一提交会在趋势与风险列表里得到互相矛盾的结论。
    """
    from app.services.prediction import resolve_review_model

    resolved = resolve_review_model(session, repository_id)
    if resolved is None:
        return set(), None
    stmt = (
        select(Prediction.commit_id)
        .join(Commit, Prediction.commit_id == Commit.id)
        .where(
            Commit.repository_id == repository_id,
            Prediction.model_run_id == resolved.model.id,
            Prediction.risk_level == RiskLevel.HIGH.value,
        )
    )
    return set(session.scalars(stmt)), resolved


def build_trend(
    session: Session,
    repository: Repository,
    *,
    months: int = DEFAULT_MONTHS,
    granularity: str = GRANULARITY_MONTH,
) -> TrendSummary:
    """按时间升序返回观察窗口内的汇总。

    `months` 是窗口期数：按月时是月数，按周时是周数。窗口以最新提交所在桶
    为终点向前推，中间空桶补 0；不能理解成「最近 N 个有提交的桶」。

    没有提交的桶补 0 是有意的：折线图若跳过空桶，会把「半年没提交」
    误画成「连续下滑」。
    """
    if granularity not in VALID_GRANULARITIES:
        raise ValueError(f"不支持的趋势粒度：{granularity}")

    max_window = MAX_WEEKS if granularity == GRANULARITY_WEEK else MAX_MONTHS
    bounded = max(1, min(months, max_window))

    rows = session.execute(
        select(Commit.id, Commit.committed_at, Commit.is_defect_introducing).where(
            Commit.repository_id == repository.id
        )
    ).all()
    if not rows:
        return TrendSummary(points=[])

    high_risk_ids, resolved = _high_risk_commit_ids(session, repository.id)

    buckets: dict[str, TrendPoint] = {}
    latest_start: date | None = None
    earliest_start: date | None = None
    for commit_id, committed_at, is_defect in rows:
        if committed_at is None:
            continue
        start = period_start(committed_at, granularity)
        latest_start = start if latest_start is None else max(latest_start, start)
        earliest_start = start if earliest_start is None else min(earliest_start, start)
        key = period_key(start, granularity)
        point = buckets.setdefault(key, TrendPoint(key))
        point.commits += 1
        if is_defect:
            point.defect_commits += 1
        if commit_id in high_risk_ids:
            point.high_risk_commits += 1

    if latest_start is None or earliest_start is None:
        return TrendSummary(points=[])

    cursor = max(shift_period(latest_start, -(bounded - 1), granularity), earliest_start)
    points: list[TrendPoint] = []
    while cursor <= latest_start:
        key = period_key(cursor, granularity)
        points.append(buckets.get(key, TrendPoint(key)))
        cursor = shift_period(cursor, 1, granularity)

    return TrendSummary(
        points=points,
        total_commits=sum(point.commits for point in points),
        defect_commits=sum(point.defect_commits for point in points),
        high_risk_commits=sum(point.high_risk_commits for point in points),
        model_run_id=resolved.model.id if resolved is not None else None,
        model_scope=getattr(resolved, "scope", None),
    )
