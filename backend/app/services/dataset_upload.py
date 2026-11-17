"""B5 CSV 上传：解析两列样本、校验质量并入库。

CSV 必需两列：`commit_hash` 与 `is_defect_introducing`。
- 标签接受 `true/false`、`1/0`、`yes/no`（不区分大小写）；空值视为未标注；
- 提交哈希接受 7~40 位十六进制，统一转小写；
- 重复提交哈希只保留首条并计数；
- 质量结论写入 `dataset.quality_note`，供数据集页直接展示。
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from uuid import uuid4

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample

HASH_COLUMN = "commit_hash"
LABEL_COLUMN = "is_defect_introducing"
HASH_PATTERN = re.compile(r"^[0-9a-f]{7,40}$")

#: 上传体积与行数上限：整个文件会读入内存再解析，必须有上限避免演示时卡死。
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_ROWS = 500_000
TRUE_VALUES = {"true", "1", "yes", "y"}
FALSE_VALUES = {"false", "0", "no", "n"}
MAX_REPORTED_ERRORS = 5


@dataclass
class QualityReport:
    """一次上传的质量结论。"""

    rows: int = 0
    valid: int = 0
    invalid: int = 0
    duplicates: int = 0
    positives: int = 0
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
            "quality_note": self.note,
        }


def _normalize_header(name: str) -> str:
    return name.strip().lstrip("\ufeff").lower()


def _parse_label(raw: str) -> tuple[bool | None, bool]:
    """返回 (标签, 是否合法)；空值合法且表示未标注。"""
    value = raw.strip().lower()
    if not value:
        return None, True
    if value in TRUE_VALUES:
        return True, True
    if value in FALSE_VALUES:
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
    if HASH_COLUMN not in headers or LABEL_COLUMN not in headers:
        raise ApiError(
            ErrorCode.DATASET_UPLOAD_INVALID,
            f"CSV 必须包含 {HASH_COLUMN} 与 {LABEL_COLUMN} 两列",
        )

    report = QualityReport()
    seen: set[str] = set()
    samples: list[DatasetSample] = []

    for line_number, row in enumerate(reader, start=2):
        report.rows += 1
        if report.rows > MAX_ROWS:
            raise ApiError(
                ErrorCode.DATASET_UPLOAD_INVALID,
                f"CSV 超过 {MAX_ROWS} 行上限",
            )
        raw_hash = (row.get(headers[HASH_COLUMN]) or "").strip().lower()
        raw_label = row.get(headers[LABEL_COLUMN]) or ""

        if not HASH_PATTERN.match(raw_hash):
            report.invalid += 1
            if len(report.errors) < MAX_REPORTED_ERRORS:
                report.errors.append(f"第 {line_number} 行提交哈希非法：{raw_hash!r}")
            continue

        label, label_ok = _parse_label(raw_label)
        if not label_ok:
            report.invalid += 1
            if len(report.errors) < MAX_REPORTED_ERRORS:
                report.errors.append(f"第 {line_number} 行标签无法识别：{raw_label!r}")
            continue

        if raw_hash in seen:
            report.duplicates += 1
            continue
        seen.add(raw_hash)

        report.valid += 1
        if label is True:
            report.positives += 1
        samples.append(DatasetSample(commit_hash=raw_hash, is_defect_introducing=label))

    if report.valid == 0:
        raise ApiError(
            ErrorCode.DATASET_QUALITY_CHECK_FAILED,
            "没有可用样本：" + (report.errors[0] if report.errors else "CSV 无有效行"),
        )

    dataset = Dataset(
        dataset_key=f"upload-{uuid4().hex[:12]}",
        name=name,
        source_url=source,
        label_scheme=LABEL_COLUMN,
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
