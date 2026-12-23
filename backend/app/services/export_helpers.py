"""CSV 导出共用的小工具。

风险清单导出（`risk_export`）与样本导出（`sample_export`）共用同一套时间格式、
CSV 渲染与安全文件名规则，避免两份拷贝各自漂移。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime

from app.models.repository import Repository


def format_datetime(value: datetime | None) -> str:
    """提交时间统一为 ISO 8601（秒级），跨库读回来的值口径一致。"""
    if value is None:
        return ""
    return value.replace(microsecond=0).isoformat()


def render_csv(header: list[str], records: list[list[str]]) -> str:
    """把表头与数据行渲染为 CSV 文本（含表头、`\\n` 换行、末尾无多余空行）。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(records)
    return buffer.getvalue()


def repository_slug(repository: Repository) -> str:
    """从仓库 URL 末段取一个可读标识（`.../apache/activemq.git` -> `activemq`）。"""
    tail = repository.url.rstrip("/").rsplit("/", 1)[-1]
    if tail.endswith(".git"):
        tail = tail[: -len(".git")]
    return tail


def repository_stem(repository: Repository) -> str:
    """生成下载文件名的安全片段；URL 末段的非字母数字字符替换为下划线。"""
    stem = "".join(
        char if char.isalnum() or char in "-_" else "_" for char in repository_slug(repository)
    ).strip("_")
    return stem or f"repository_{repository.id}"


def export_filename(repository: Repository, prefix: str, suffix: str = "") -> str:
    """生成 `<prefix>_<仓库片段>[_<suffix>].csv` 形式的下载文件名。"""
    tail = f"_{suffix}" if suffix else ""
    return f"{prefix}_{repository_stem(repository)}{tail}.csv"
