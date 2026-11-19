"""上传公开数据集：自动识别列名、解析样本并入库（原 B5 CSV 上传）。

列约定由 `detect_layout` 自动识别，因此原始数据集 CSV（Kamei 每个项目一份）
可以直接拖进来：
- 提交标识：`commit_hash` / `transactionid` / `commit`；
- 标签：`is_buggy` / `is_defect_introducing` / `bug`；
- 可选：提交时间列与 14 维特征列——有则可直接训练，没有则只能登记与统计。

去重规则：同一提交哈希只保留首条并计数；标签无法识别的行计入无效。
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from uuid import uuid4

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.offline.datasets import CsvLayout, detect_layout, parse_commit_date
from app.offline.features import FEATURE_TO_COLUMN

#: 上传体积与行数上限：整个文件会读入内存再解析，必须有上限避免演示时卡死。
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_ROWS = 500_000
MAX_REPORTED_ERRORS = 5


@dataclass
class QualityReport:
    """一次上传的质量结论。"""

    rows: int = 0
    valid: int = 0
    invalid: int = 0
    duplicates: int = 0
    positives: int = 0
    trainable: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def note(self) -> str:
        rate = f"{self.positives / self.valid:.1%}" if self.valid else "—"
        parts = [
            f"共 {self.rows} 行",
            f"有效 {self.valid}",
            f"无效 {self.invalid}",
            f"重复 {self.duplicates}",
            f"正例 {self.positives}（{rate}）",
            f"可训练 {self.trainable}",
        ]
        if self.errors:
            parts.append("；首个问题：" + self.errors[0])
        return "；".join(parts)

    def as_dict(self) -> dict:
        return {
            "rows": self.rows,
            "valid": self.valid,
            "invalid": self.invalid,
            "duplicates": self.duplicates,
            "positives": self.positives,
            "trainable": self.trainable,
            "quality_note": self.note,
        }


def _normalize_header(name: str) -> str:
    return name.strip().lstrip("\ufeff")


def _is_commit_hash(raw: str) -> bool:
    """提交标识接受 git 短/长哈希与 Kamei 的纯数字 transactionid（十六进制字符集）。"""
    if not raw or len(raw) > 40:
        return False
    return all(char in "0123456789abcdefABCDEF" for char in raw)


def _parse_label(raw: str, layout: CsvLayout) -> tuple[bool | None, bool]:
    """返回 (标签, 是否合法)；空值合法且表示未标注。"""
    value = raw.strip().lower()
    if not value:
        return None, True
    if value in layout.label_true_values:
        return True, True
    if value in layout.label_false_values:
        return False, True
    return None, False


def import_csv_samples(
    session: Session,
    *,
    name: str,
    source: str | None,
    content: bytes,
) -> tuple[Dataset, QualityReport]:
    """解析 CSV 并落库，返回数据集记录与质量报告。"""
    if len(content) > MAX_UPLOAD_BYTES:
        raise ApiError(
            ErrorCode.DATASET_UPLOAD_INVALID,
            f"文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB 上限",
        )

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ApiError(ErrorCode.DATASET_UPLOAD_INVALID, "CSV 不是 UTF-8 编码") from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ApiError(ErrorCode.DATASET_UPLOAD_INVALID, "CSV 为空")

    headers = {_normalize_header(field): field for field in reader.fieldnames if field}
    try:
        layout = detect_layout(headers.keys())
    except ApiError as exc:
        # 上传接口把「缺列」当作格式错误（400），与质量校验失败（422）区分开
        raise ApiError(ErrorCode.DATASET_UPLOAD_INVALID, exc.message) from exc
    feature_columns = dict(layout.feature_columns or {})

    report = QualityReport()
    seen: set[str] = set()
    samples: list[DatasetSample] = []

    for line_number, row in enumerate(reader, start=2):
        report.rows += 1
        if report.rows > MAX_ROWS:
            raise ApiError(ErrorCode.DATASET_UPLOAD_INVALID, f"CSV 超过 {MAX_ROWS} 行上限")

        raw_hash = (row.get(headers[layout.commit_column]) or "").strip()
        raw_label = row.get(headers[layout.label_column]) or ""

        if not _is_commit_hash(raw_hash):
            report.invalid += 1
            if len(report.errors) < MAX_REPORTED_ERRORS:
                report.errors.append(f"第 {line_number} 行提交标识非法：{raw_hash!r}")
            continue

        label, label_ok = _parse_label(raw_label, layout)
        if not label_ok:
            report.invalid += 1
            if len(report.errors) < MAX_REPORTED_ERRORS:
                report.errors.append(f"第 {line_number} 行标签无法识别：{raw_label!r}")
            continue

        if raw_hash in seen:
            report.duplicates += 1
            continue
        seen.add(raw_hash)

        committed_at = (
            parse_commit_date(row.get(headers[layout.date_column]))
            if layout.date_column and headers.get(layout.date_column)
            else None
        )
        defect_type = (
            (
                row.get(headers.get(layout.defect_type_column, layout.defect_type_column)) or ""
            ).strip()
            if layout.defect_type_column
            else ""
        ) or None
        source_project = (
            (row.get(headers.get(layout.project_column, layout.project_column)) or "").strip()
            if layout.project_column
            else ""
        ) or None
        features: dict[str, float] = {}
        for column, canonical in feature_columns.items():
            raw_value = row.get(headers.get(column, column))
            if raw_value is None or str(raw_value).strip() == "":
                continue
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                features = {}
                break
            features[canonical] = value
            features[FEATURE_TO_COLUMN.get(canonical, canonical)] = value

        report.valid += 1
        if label is True:
            report.positives += 1
        trainable = label is not None and committed_at is not None and bool(features)
        if trainable:
            report.trainable += 1
        samples.append(
            DatasetSample(
                commit_hash=raw_hash,
                is_defect_introducing=label,
                defect_type=defect_type,
                source_project=source_project,
                committed_at=committed_at,
                features=features or None,
            )
        )

    if report.valid == 0:
        raise ApiError(
            ErrorCode.DATASET_QUALITY_CHECK_FAILED,
            "没有可用样本：" + (report.errors[0] if report.errors else "CSV 无有效行"),
        )

    dataset = Dataset(
        dataset_key=f"upload-{uuid4().hex[:12]}",
        name=name,
        source_url=source,
        label_scheme=layout.label_column,
        sample_count=report.valid,
        rows_total=report.rows,
        rows_invalid=report.invalid,
        rows_duplicate=report.duplicates,
        positives=report.positives,
        quality_note=report.note,
    )
    session.add(dataset)
    session.flush()

    for sample in samples:
        sample.dataset_id = dataset.id
        session.add(sample)

    session.commit()
    session.refresh(dataset)
    return dataset, report


def dataset_samples(
    session: Session, dataset_id: int, *, page: int, size: int
) -> tuple[int, list[DatasetSample]]:
    """分页返回某数据集的上传样本。"""
    query = (
        session.query(DatasetSample)
        .filter(DatasetSample.dataset_id == dataset_id)
        .order_by(DatasetSample.id)
    )
    total = query.count()
    items = query.offset((page - 1) * size).limit(size).all()
    return total, items


def dataset_stats(session: Session, dataset_id: int) -> dict:
    """返回某数据集的标签与缺陷类型分布，供数据集页做质量概览。"""
    base = select(DatasetSample).where(DatasetSample.dataset_id == dataset_id)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    labeled = (
        session.scalar(
            select(func.count())
            .select_from(DatasetSample)
            .where(
                DatasetSample.dataset_id == dataset_id,
                DatasetSample.is_defect_introducing.is_not(None),
            )
        )
        or 0
    )
    positives = (
        session.scalar(
            select(func.count())
            .select_from(DatasetSample)
            .where(
                DatasetSample.dataset_id == dataset_id,
                DatasetSample.is_defect_introducing.is_(True),
            )
        )
        or 0
    )
    type_rows = session.execute(
        select(DatasetSample.defect_type, func.count())
        .where(
            DatasetSample.dataset_id == dataset_id,
            DatasetSample.defect_type.is_not(None),
        )
        .group_by(DatasetSample.defect_type)
        .order_by(func.count().desc(), DatasetSample.defect_type)
    ).all()
    project_totals = session.execute(
        select(DatasetSample.source_project, func.count())
        .where(DatasetSample.dataset_id == dataset_id)
        .group_by(DatasetSample.source_project)
        .order_by(func.count().desc())
    ).all()
    project_positives = dict(
        session.execute(
            select(DatasetSample.source_project, func.count())
            .where(
                DatasetSample.dataset_id == dataset_id,
                DatasetSample.is_defect_introducing.is_(True),
            )
            .group_by(DatasetSample.source_project)
        ).all()
    )
    return {
        "total": total,
        "labeled": labeled,
        "positives": positives,
        "negatives": labeled - positives,
        "unlabeled": total - labeled,
        "defect_types": dict(type_rows),
        "projects": {
            project or "未标注项目": {
                "total": count,
                "positives": project_positives.get(project, 0),
            }
            for project, count in project_totals
        },
    }


def dataset_match_stats(session: Session, dataset_id: int, repository_id: int) -> dict:
    """统计数据集里有多少提交能和指定仓库的特征样本按哈希匹配。

    公开数据集通常来自多个项目，未匹配的样本不能用于该仓库的训练；
    页面用这组数字提前告诉用户「导入成功」不等于「可用于本仓库」。
    """
    total = (
        session.scalar(
            select(func.count())
            .select_from(DatasetSample)
            .where(DatasetSample.dataset_id == dataset_id)
        )
        or 0
    )
    matched = (
        session.scalar(
            select(func.count())
            .select_from(DatasetSample)
            .join(
                Commit,
                and_(
                    Commit.commit_hash == DatasetSample.commit_hash,
                    Commit.repository_id == repository_id,
                ),
            )
            .where(DatasetSample.dataset_id == dataset_id)
        )
        or 0
    )
    matched_positives = (
        session.scalar(
            select(func.count())
            .select_from(DatasetSample)
            .join(
                Commit,
                and_(
                    Commit.commit_hash == DatasetSample.commit_hash,
                    Commit.repository_id == repository_id,
                ),
            )
            .where(
                DatasetSample.dataset_id == dataset_id,
                DatasetSample.is_defect_introducing.is_(True),
            )
        )
        or 0
    )
    return {
        "total": total,
        "matched": matched,
        "unmatched": total - matched,
        "matched_positives": matched_positives,
    }
