"""风险清单导出（任务 7.11）。

把某仓库在当前生效模型下的风险提交清单导出为 CSV，**行集与 API-03 列表在
同一筛选条件下完全一致**——这是规格里写明的验收点（见
`openspec/changes/add-defect-dashboard/specs/web-console/spec.md`
「导出风险清单」场景）。

设计取舍：

- **复用 `PredictionRepo` 的过滤条件**：导出的筛选语义必须与列表接口同源，
  否则用户在界面上看到 120 条、导出得到 118 条，是典型的对账困难。
  因此不另写 SQL，直接用仓储层同一个 `_filtered_stmt`。
- **导出不分页**：导出的意义是「把当前筛选结果全部带走」。单仓库提交数受
  `max_commits` 约束（默认 2000、上限 10000），一次性取出可接受；
  真到需要分批时再说，不预先引入流式分块增加复杂度。
- **百分数还是小数**：`risk_probability` 导出 0~1 的原始小数（6 位），
  不换算成百分数。CSV 要能被脚本直接读去做计算，带 `%` 符号反而要再清洗。
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.repository import Repository
from app.repositories import ModelRunRepo, PredictionRepo
from app.services.prediction import SORT_RISK_DESC, VALID_SORTS

#: 导出列序。前 5 列是规格要求的最低集合，后 4 列是便于对账的补充信息。
#: 列序是对外契约，已发布后不得随意调整。
EXPORT_COLUMNS: tuple[str, ...] = (
    "commit_hash",
    "author",
    "committed_at",
    "risk_probability",
    "risk_level",
    "lines_added",
    "lines_deleted",
    "files_changed",
    "is_defect_introducing",
)


@dataclass(frozen=True)
class RiskListExport:
    """一次导出的结果：CSV 文本、建议文件名与行数。"""

    content: str
    filename: str
    row_count: int


def _format_datetime(value: datetime | None) -> str:
    """提交时间统一为 ISO 8601（秒级），与样本集导出口径一致。"""
    if value is None:
        return ""
    return value.replace(microsecond=0).isoformat()


def _format_probability(value: float | None) -> str:
    """缺陷概率保留 6 位小数；缺失写空串而不是 0。"""
    if value is None:
        return ""
    return f"{value:.6f}"


def _format_label(value: bool | None) -> str:
    """缺陷标签：未标注（SZZ 未覆盖）导出空串，不猜成 0。"""
    if value is None:
        return ""
    return "1" if value else "0"


def _render(header: list[str], records: list[list[str]]) -> str:
    """渲染为 CSV 文本：含表头、`\\n` 换行、末尾无多余空行。"""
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


def _filename(repository: Repository, risk_level: str | None) -> str:
    """生成下载文件名；带筛选时把等级拼进名字，便于区分多次导出。"""
    stem = "".join(
        char if char.isalnum() or char in "-_" else "_" for char in _repository_slug(repository)
    ).strip("_")
    safe_stem = stem or f"repository_{repository.id}"
    suffix = f"_{risk_level.lower()}" if risk_level else ""
    return f"risk_commits_{safe_stem}{suffix}.csv"


def export_risk_list(
    session: Session,
    repository: Repository,
    *,
    sort: str = SORT_RISK_DESC,
    risk_level: str | None = None,
) -> RiskListExport:
    """导出某仓库的风险清单 CSV。

    - 仓库在当前生效模型下**完全没有预测** → `PREDICTION_NOT_READY`
    - 筛选条件无匹配（但该仓库有预测） → 返回**仅表头**的空 CSV，不报错
      （与列表接口「筛选结果为空」的语义保持一致：这是正常的空结果）
    """
    if sort not in VALID_SORTS:
        sort = SORT_RISK_DESC

    model = ModelRunRepo(session).get_active()
    if model is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    repo = PredictionRepo(session)
    # 「未就绪」的判据与列表接口一致：该仓库/模型下一条预测都没有
    if repo.count_by_repository(repository.id, model_run_id=model.id) == 0:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)

    rows = repo.list_all_by_repository(
        repository.id,
        model_run_id=model.id,
        sort=sort,
        risk_level=risk_level,
    )

    records: list[list[str]] = []
    for prediction, commit in rows:
        records.append(
            [
                commit.commit_hash,
                commit.author or "",
                _format_datetime(commit.committed_at),
                _format_probability(prediction.risk_probability),
                prediction.risk_level,
                str(commit.lines_added),
                str(commit.lines_deleted),
                str(commit.files_changed),
                _format_label(commit.is_defect_introducing),
            ]
        )

    return RiskListExport(
        content=_render(list(EXPORT_COLUMNS), records),
        filename=_filename(repository, risk_level),
        row_count=len(records),
    )
