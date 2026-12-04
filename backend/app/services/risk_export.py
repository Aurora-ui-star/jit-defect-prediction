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
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import PredictionRepo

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
    #: 产出这些预测的模型与来源，供接口写入响应头，说明「导出的是哪个模型的结果」
    model_run_id: int | None = None
    model_scope: str | None = None


def export_risk_list(
    session: Session,
    repository: Repository,
    *,
    sort: str = "risk_desc",
    risk_level: str | None = None,
) -> RiskExport:
    """导出某仓库在当前筛选条件下的风险清单。

    - 无可用模型 → PREDICTION_NOT_READY（与列表接口一致）
    - 筛选后没有匹配行 → 表头完整的空 CSV，不报错
    """
    from app.services.prediction import resolve_review_model

    resolved = resolve_review_model(session, repository.id)
    if resolved is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)
    model = resolved.model

    rows = PredictionRepo(session).list_all_by_repository(
        repository.id,
        model_run_id=model.id,
        sort=sort,
        risk_level=risk_level,
        feature_set=model.feature_set,
    )

    records = [_record(prediction, commit) for prediction, commit in rows]
    return RiskExport(
        content=_render(list(COLUMNS), records),
        filename=_filename(repository),
        row_count=len(records),
        model_run_id=model.id,
        model_scope=resolved.scope,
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
