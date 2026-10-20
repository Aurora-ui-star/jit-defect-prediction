"""缺陷引入趋势聚合（API-05）。

按月汇总某仓库的提交量、缺陷引入量、高风险提交量，供趋势看板展示。

**为什么在应用层聚合**：仓库提交数受 `max_commits` 上限约束（默认 2000、最大 10000），
量级很小；而按月份聚合在不同数据库上写法不同（SQLite 用 `strftime`、MySQL 用
`date_format`），为跨库兼容去拼方言不划算。这里只取必要列再在内存里分桶。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository

#: 默认观察月数
DEFAULT_MONTHS = 12
#: 月数上限，避免一次返回过多数据点
MAX_MONTHS = 36


@dataclass
class TrendPoint:
    """一个月的汇总。"""

    period: str
    commits: int = 0
    defect_commits: int = 0
    high_risk_commits: int = 0

    @property
    def defect_rate(self) -> float:
        """缺陷引入比例；当月无提交时为 0，避免除零。"""
        return self.defect_commits / self.commits if self.commits else 0.0


@dataclass
class TrendSummary:
    """整个观察窗口的汇总与环比。"""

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
        """最近一个月相对上个月的缺陷引入比例变化；不足两个月时返回 None。"""
        if len(self.points) < 2:
            return None
        return self.points[-1].defect_rate - self.points[-2].defect_rate


def _month_key(value: datetime) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def _month_range(first: str, last: str) -> list[str]:
    """生成 first..last 之间连续的月份键，用于补齐没有提交的空月。"""
    year, month = int(first[:4]), int(first[5:])
    end = (int(last[:4]), int(last[5:]))
    keys: list[str] = []
    while (year, month) <= end:
        keys.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            month = 1
            year += 1
    return keys


def _offset_month(key: str, delta: int) -> str:
    """把 2026-05 这类月份键平移 delta 个月，delta 可为负。"""
    total = int(key[:4]) * 12 + (int(key[5:]) - 1) + delta
    year, month = divmod(total, 12)
    return f"{year:04d}-{month + 1:02d}"


def build_trend(
    session: Session, repository: Repository, *, months: int = DEFAULT_MONTHS
) -> TrendSummary:
    """按时间升序返回最近 `months` 个自然月的汇总。

    窗口以**最新提交所在的月**为终点向前推，因此返回的点数最多为 `months`
    （仓库历史不足时从最早提交月算起）。不能理解成「最近 N 个有提交的月」——
    那样中间有空月时会补出超过 N 个点，且窗口外的提交会被静默丢弃。

    没有提交的月份补 0 是有意的：折线图若跳过空月，会把「半年没提交」
    误画成「连续下滑」。
    """
    bounded = max(1, min(months, MAX_MONTHS))

    rows = session.execute(
        select(Commit.id, Commit.committed_at, Commit.is_defect_introducing).where(
            Commit.repository_id == repository.id
        )
    ).all()
    if not rows:
        return TrendSummary(points=[])

    high_risk_ids = set(
        session.scalars(
            select(Prediction.commit_id)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(
                Commit.repository_id == repository.id,
                Prediction.risk_level == RiskLevel.HIGH.value,
            )
        )
    )

    buckets: dict[str, TrendPoint] = {}
    for commit_id, committed_at, is_defect in rows:
        if committed_at is None:
            continue
        key = _month_key(committed_at)
        point = buckets.setdefault(key, TrendPoint(key))
        point.commits += 1
        if is_defect:
            point.defect_commits += 1
        if commit_id in high_risk_ids:
            point.high_risk_commits += 1

    existing = sorted(buckets)
    latest = existing[-1]
    # 以最新提交月为终点向前推 bounded-1 个月；不足则从最早提交月起
    first = max(_offset_month(latest, -(bounded - 1)), existing[0])
    keys = _month_range(first, latest)
    points = [buckets.get(key, TrendPoint(key)) for key in keys]

    return TrendSummary(
        points=points,
        total_commits=sum(point.commits for point in points),
        defect_commits=sum(point.defect_commits for point in points),
        high_risk_commits=sum(point.high_risk_commits for point in points),
    )
