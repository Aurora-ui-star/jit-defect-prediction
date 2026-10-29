"""风险清单导出（任务 7.11）。

把某仓库当前筛选条件下的风险提交导出为 CSV。列序是对外契约：

    提交哈希 → 作者 → 提交时间 → 缺陷概率 → 风险等级

行集 MUST 与风险列表接口在同一组筛选条件下的结果一致；导出**不分页**，一次给出
全部匹配行（单仓库提交数受 `max_commits` 上限约束，默认 2000、最大 10000）。

空结果返回**表头完整**的空 CSV 而不是报错——规格允许「表头完整的空 CSV 或明确提示」，
与列表页「筛选为空」的语义保持一致。
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import ModelRunRepo, PredictionRepo
from app.services.trend import GRANULARITY_MONTH, period_bounds

#: 固定列序（见模块 docstring），一经发布不得随意调整。
COLUMNS: tuple[str, ...] = (
    "commit_hash",
    "author",
    "committed_at",
    "risk_probability",
    "risk_level",
)


@dataclass(frozen=True)
class RiskExport:
    """一次导出的结果：CSV 文本、建议文件名与数据行数。"""

    content: str
    filename: str
    row_count: int


def export_risk_list(
    session: Session,
    repository: Repository,
    *,
    sort: str = "risk_desc",
    risk_level: str | None = None,
    modules: Sequence[str] | None = None,
    periods: Sequence[str] | None = None,
    granularity: str = GRANULARITY_MONTH,
) -> RiskExport:
    """导出某仓库在当前筛选条件下的风险清单（7.19）。

    - 无生效模型 → PREDICTION_NOT_READY（与列表接口一致）
    - 筛选后没有匹配行 → 表头完整的空 CSV，不报错

    **筛选条件必须与列表接口完全一致**：这是接口对用户的既有承诺
    「导出 = 屏幕所见」。若下钻到某模块后导出仍给全仓数据，
    用户会以为这 600 条都属于该模块，拿去分配评审就出错了。
    """
    parsed_periods: list[tuple[datetime, datetime]] = []
    for key in periods or ():
        try:
            parsed_periods.append(period_bounds(key, granularity))
        except ValueError as exc:
            raise ApiError(ErrorCode.PERIOD_INVALID, str(exc)) from exc

    model = ModelRunRepo(session).get_active()
    if model is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    rows = PredictionRepo(session).list_all_by_repository(
        repository.id,
        model_run_id=model.id,
        sort=sort,
        risk_level=risk_level,
        modules=modules,
        periods=parsed_periods,
    )

    records = [_record(prediction, commit) for prediction, commit in rows]
    return RiskExport(
        content=_render(list(COLUMNS), records),
        filename=_filename(repository),
        row_count=len(records),
    )


def _record(prediction: Prediction, commit: Commit) -> list[str]:
    return [
        commit.commit_hash,
        commit.author or "",
        _format_datetime(commit.committed_at),
        f"{prediction.risk_probability:.6f}",
        prediction.risk_level,
    ]


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.replace(microsecond=0).isoformat()


def _render(header: list[str], records: list[list[str]]) -> str:
    """渲染 CSV 文本：`\\n` 换行、末尾不留多余空行。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(records)
    return buffer.getvalue()


def _repository_slug(repository: Repository) -> str:
    """从仓库 URL 末段取可读标识（`.../apache/activemq.git` -> `activemq`）。"""
    tail = repository.url.rstrip("/").rsplit("/", 1)[-1]
    if tail.endswith(".git"):
        tail = tail[: -len(".git")]
    return tail


def _filename(repository: Repository) -> str:
    """生成下载文件名；URL 末段的非字母数字字符替换为下划线。"""
    stem = "".join(
        char if char.isalnum() or char in "-_" else "_" for char in _repository_slug(repository)
    ).strip("_")
    safe_stem = stem or f"repository_{repository.id}"
    return f"risk_commits_{safe_stem}.csv"
