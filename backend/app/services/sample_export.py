"""样本集导出（任务 4.10）。

把某仓库的样本集按所选特征集导出为 CSV。列序是对外契约（见本变更 proposal.md
「Impact」），一经发布不得随意调整：

    提交哈希 → 作者 → 提交时间 → 是否引入缺陷 → 缺陷类型
    → Kamei 14 项专家特征 → 特征集标识 → （语义特征集）语义向量各维

**为什么在应用层拼装 CSV**：单仓库提交数受 `max_commits` 上限约束（默认 2000、
最大 10000），量级很小；`csv` 标准库能正确处理含逗号、引号、换行的字段，比手拼
字符串安全，也避免为跨库兼容去写方言 SQL。
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.feature_vector import FEATURE_NAMES, FeatureSet
from app.models.repository import Repository
from app.repositories.commit import CommitRepo
from app.repositories.feature_vector import FeatureVectorRepo

#: 固定列前缀：提交标识、缺陷标签
META_COLUMNS: tuple[str, ...] = (
    "commit_hash",
    "author",
    "committed_at",
    "is_defect_introducing",
    "defect_type",
)

#: 特征集标识列，位于专家特征之后、语义向量之前
FEATURE_SET_COLUMN = "feature_set"


class FeatureNotReadyError(RuntimeError):
    """所选特征集下还没有任何特征被计算出来。"""


class InvalidFeatureSetError(ValueError):
    """特征集取值不在约定的两类之内。"""


@dataclass(frozen=True)
class SampleExport:
    """一次导出的结果：CSV 文本与建议的文件名。"""

    content: str
    filename: str
    row_count: int


def parse_feature_set(value: str) -> FeatureSet:
    """把请求参数转换为特征集枚举；非法取值抛 `InvalidFeatureSetError`。"""
    try:
        return FeatureSet(value)
    except ValueError as exc:
        allowed = "、".join(item.value for item in FeatureSet)
        raise InvalidFeatureSetError(f"特征集只能是 {allowed}，收到 {value!r}") from exc


def build_header(feature_set: FeatureSet, *, semantic_dim: int = 0) -> list[str]:
    """构造 CSV 表头；语义特征集在末尾追加语义向量列。"""
    header = [*META_COLUMNS, *FEATURE_NAMES, FEATURE_SET_COLUMN]
    if feature_set is FeatureSet.KAMEI14_SEMANTIC:
        header.extend(f"semantic_{index}" for index in range(semantic_dim))
    return header


def _format_datetime(value: datetime | None) -> str:
    """提交时间统一为 ISO 8601（秒级），跨库读回来的值口径一致。"""
    if value is None:
        return ""
    return value.replace(microsecond=0).isoformat()


def _format_label(value: bool | None) -> str:
    """缺陷标签：未标注的提交导出为空串，而不是猜测成 0。"""
    if value is None:
        return ""
    return "1" if value else "0"


def _format_feature(value: object) -> str:
    """特征值转字符串；浮点保留 6 位小数，避免二进制浮点噪声写进 CSV。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def _semantic_dim(semantic_vectors: list[list[float] | None]) -> int:
    """取语义向量维度的最大值；缺失或空向量不参与定维。

    语义特征集下不同运行可能写出不同维度（更换预训练模型），取最大值可保证
    任何一条样本的向量都能完整落盘，缺位补空串。
    """
    return max((len(vector) for vector in semantic_vectors if vector), default=0)


def export_samples(
    session: Session, repository: Repository, feature_set: FeatureSet
) -> SampleExport:
    """导出某仓库在指定特征集下的样本集。

    无可用样本时返回**表头完整**的空 CSV，而不是报错——调用方据此判断「有仓库、
    但还没样本」，与「特征没算」是两回事。
    """
    feature_repo = FeatureVectorRepo(session)
    rows = feature_repo.list_by_repository(
        repository.id,
        feature_set=feature_set.value,
        include_superset=feature_set is FeatureSet.KAMEI14,
    )

    if not rows:
        commit_count = CommitRepo(session).count_by_repository(repository.id)
        # 仓库有提交却一条特征都没有 → 特征没算，属于错误而不是空结果
        if commit_count > 0:
            raise FeatureNotReadyError(
                f"仓库 {repository.id} 在特征集 {feature_set.value} 下尚无特征，特征尚未计算完成"
            )
        return SampleExport(
            content=_render(build_header(feature_set), []),
            filename=_filename(repository, feature_set),
            row_count=0,
        )

    semantic_dim = _semantic_dim([vector.semantic_vector for vector, _ in rows])
    header = build_header(feature_set, semantic_dim=semantic_dim)

    records: list[list[str]] = []
    for vector, commit in rows:
        record = [
            commit.commit_hash,
            commit.author or "",
            _format_datetime(commit.committed_at),
            _format_label(commit.is_defect_introducing),
            commit.defect_type or "",
            *(_format_feature(getattr(vector, name)) for name in FEATURE_NAMES),
            vector.feature_set,
        ]
        if feature_set is FeatureSet.KAMEI14_SEMANTIC:
            semantic = list(vector.semantic_vector or [])
            semantic.extend([None] * (semantic_dim - len(semantic)))
            record.extend(_format_feature(value) for value in semantic)
        records.append(record)

    return SampleExport(
        content=_render(header, records),
        filename=_filename(repository, feature_set),
        row_count=len(records),
    )


def _render(header: list[str], records: list[list[str]]) -> str:
    """把表头与数据行渲染为 CSV 文本（含表头、`\\n` 换行、末尾无多余空行）。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(records)
    return buffer.getvalue()


def _repository_slug(repository: Repository) -> str:
    """从仓库 URL 末段取一个可读标识（`.../apache/activemq.git` -> `activemq`）。"""
    tail = repository.url.rstrip("/").rsplit("/", 1)[-1]
    if tail.endswith(".git"):
        tail = tail[: -len(".git")]
    return tail


def _filename(repository: Repository, feature_set: FeatureSet) -> str:
    """生成下载文件名；URL 末段里的非字母数字字符替换为下划线。"""
    stem = "".join(
        char if char.isalnum() or char in "-_" else "_" for char in _repository_slug(repository)
    ).strip("_")
    safe_stem = stem or f"repository_{repository.id}"
    return f"samples_{safe_stem}_{feature_set.value.replace('+', '_')}.csv"
