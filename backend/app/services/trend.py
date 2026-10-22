"""缺陷引入趋势聚合（API-05）。

按**月**或**周**汇总某仓库的提交量、缺陷引入量与高风险提交量，供趋势看板展示。

**为什么在应用层聚合**：仓库提交数受 `max_commits` 上限约束（默认 2000、最大 10000），
量级很小；而按月/周聚合在不同数据库上写法不同（SQLite 用 `strftime`、MySQL 用
`date_format`），为跨库兼容去拼方言不划算。这里只取必要列再在内存里分桶。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository
from app.repositories import ModelRunRepo

GRANULARITY_MONTH = "month"
GRANULARITY_WEEK = "week"
VALID_GRANULARITIES = (GRANULARITY_MONTH, GRANULARITY_WEEK)

#: 默认窗口期数（月 / 周）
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
    """返回该时间点所属时间桶的第一天（周桶取 ISO 周的周一）。"""
    if granularity == GRANULARITY_WEEK:
        iso = value.isocalendar()
        return date.fromisocalendar(iso.year, iso.week, 1)
    return date(value.year, value.month, 1)


def period_key(start: date, granularity: str) -> str:
    """时间桶的标识：`2026-05`（月）或 `2026-W18`（周）。"""
    if granularity == GRANULARITY_WEEK:
        iso = start.isocalendar()
        return f"{iso.year:04d}-W{iso.week:02d}"
    return f"{start.year:04d}-{start.month:02d}"


def shift_period(start: date, steps: int, granularity: str) -> date:
    """把时间桶起点平移 steps 个桶（可正可负）。"""
    if granularity == GRANULARITY_WEEK:
        return start + timedelta(weeks=steps)
    total = start.year * 12 + (start.month - 1) + steps
    year, month = divmod(total, 12)
    return date(year, month + 1, 1)


def _high_risk_commit_ids(session: Session, repository_id: int) -> set[int]:
    """返回在当前**生效模型**下被判为高风险的提交 ID。

    与 API-03 保持同一口径：只认生效模型的预测，否则同一提交在不同模型下
    会既算高风险又不算，看板与列表会自相矛盾。
    """
    active = ModelRunRepo(session).get_active()
    if active is None:
        return set()
    stmt = (
        select(Prediction.commit_id)
        .join(Commit, Prediction.commit_id == Commit.id)
        .where(
            Commit.repository_id == repository_id,
            Prediction.model_run_id == active.id,
            Prediction.risk_level == RiskLevel.HIGH.value,
        )
    )
    return set(session.scalars(stmt))


def build_trend(
    session: Session,
    repository: Repository,
    *,
    months: int = DEFAULT_MONTHS,
    granularity: str = GRANULARITY_MONTH,
) -> TrendSummary:
    """按时间升序返回最近 `months` 个时间桶的汇总。

    `months` 表示**窗口期数**：`granularity="week"` 时是周数，否则是月数。
    窗口以**最新提交所在的时间桶**为终点向前推，因此点数最多为窗口期数
    （仓库历史不足时从最早提交桶算起）。不能理解成「最近 N 个有提交的桶」——
    那样中间有空桶时会补出超过 N 个点，且窗口外的提交会被静默丢弃。

    没有提交的桶补 0 是有意的：折线图若跳过空桶，会把「半年没提交」误画成「连续下滑」。
    """
    if granularity not in VALID_GRANULARITIES:
        granularity = GRANULARITY_MONTH
    bounded = max(1, months)

    rows = session.execute(
        select(Commit.id, Commit.committed_at, Commit.is_defect_introducing).where(
            Commit.repository_id == repository.id
        )
    ).all()
    if not rows:
        return TrendSummary(points=[])

    high_risk_ids = _high_risk_commit_ids(session, repository.id)

    buckets: dict[str, TrendPoint] = {}
    latest_start: date | None = None
    earliest_start: date | None = None
    for commit_id, committed_at, is_defect in rows:
        if committed_at is None:
            continue
        start = period_start(committed_at, granularity)
        latest_start = start if latest_start is None else max(latest_start, start)
        earliest_start = start if earliest_start is None else min(earliest_start, start)
        point = buckets.setdefault(
            period_key(start, granularity), TrendPoint(period_key(start, granularity))
        )
        point.commits += 1
        if is_defect:
            point.defect_commits += 1
        if commit_id in high_risk_ids:
            point.high_risk_commits += 1

    if latest_start is None or earliest_start is None:
        return TrendSummary(points=[])

    first_start = max(shift_period(latest_start, -(bounded - 1), granularity), earliest_start)
    points: list[TrendPoint] = []
    cursor = first_start
    while cursor <= latest_start:
        key = period_key(cursor, granularity)
        points.append(buckets.get(key, TrendPoint(key)))
        cursor = shift_period(cursor, 1, granularity)

    return TrendSummary(
        points=points,
        total_commits=sum(point.commits for point in points),
        defect_commits=sum(point.defect_commits for point in points),
        high_risk_commits=sum(point.high_risk_commits for point in points),
    )
