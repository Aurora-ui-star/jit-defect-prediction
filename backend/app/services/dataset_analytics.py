"""公开数据集的分析口径：统计、按年标签、特征分布与导出。

数据来自 `dataset_sample`（导入或上传时落库），不依赖仓库。
与仓库样本的差异：数据集在导入阶段已完成去重和无效行剔除，因此这里不做清洗。
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample


def _load_dataset(session: Session, dataset_id: int) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND, f"数据集 {dataset_id} 不存在")
    return dataset


def _samples(session: Session, dataset_id: int) -> list[DatasetSample]:
    return list(
        session.scalars(
            select(DatasetSample)
            .where(DatasetSample.dataset_id == dataset_id)
            .order_by(DatasetSample.id)
        )
    )


def dataset_stats(session: Session, dataset_id: int) -> dict:
    """总数 / 已标注 / 缺陷数 / 正例率 / 重复 / 缺特征。"""
    _load_dataset(session, dataset_id)
    rows = _samples(session, dataset_id)
    total = len(rows)
    labeled = sum(1 for row in rows if row.is_defect_introducing is not None)
    defects = sum(1 for row in rows if row.is_defect_introducing is True)
    duplicates = total - len({row.commit_hash for row in rows})
    missing = sum(1 for row in rows if not row.features)
    return {
        "total": total,
        "labeled": labeled,
        "defects": defects,
        "positive_rate": None if labeled == 0 else defects / labeled,
        "duplicates": duplicates,
        "missing": missing,
        "inconsistent": 0,
        "last_cleaning_at": None,
    }


def dataset_label_stats(session: Session, dataset_id: int) -> dict:
    """按年统计标签；只统计有提交时间与标签的样本。"""
    _load_dataset(session, dataset_id)
    buckets: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for row in _samples(session, dataset_id):
        if row.committed_at is None or row.is_defect_introducing is None:
            continue
        item = buckets[row.committed_at.year]
        item[0] += 1
        item[1] += 1 if row.is_defect_introducing else 0
    items = [
        {
            "period": str(year),
            "total": counts[0],
            "labeled": counts[0],
            "defects": counts[1],
            "positive_rate": None if counts[0] == 0 else counts[1] / counts[0],
        }
        for year, counts in sorted(buckets.items())
    ]
    return {"granularity": "year", "buckets": items}


def dataset_feature_distribution(
    session: Session, dataset_id: int, *, feature: str, bins: int
) -> dict:
    """返回某特征的分桶分布；没有特征值的样本不计入。"""
    _load_dataset(session, dataset_id)
    values: list[float] = []
    for row in _samples(session, dataset_id):
        raw = (row.features or {}).get(feature)
        if isinstance(raw, (int, float)):
            values.append(float(raw))
    if not values:
        return {
            "feature": feature,
            "stage": "before",
            "available": False,
            "reason": "该数据集没有这一维特征",
            "total": 0,
            "bins": [],
        }
    low, high = min(values), max(values)
    if low == high:
        return {
            "feature": feature,
            "stage": "before",
            "available": True,
            "reason": None,
            "total": len(values),
            "bins": [{"from": low, "to": high, "count": len(values)}],
        }
    width = (high - low) / bins
    counts = [0] * bins
    for value in values:
        index = min(int((value - low) / width), bins - 1)
        counts[index] += 1
    items = [
        {"from": low + index * width, "to": low + (index + 1) * width, "count": count}
        for index, count in enumerate(counts)
    ]
    return {
        "feature": feature,
        "stage": "before",
        "available": True,
        "reason": None,
        "total": len(values),
        "bins": items,
    }


@dataclass(frozen=True)
class DatasetExport:
    filename: str
    content: str
    row_count: int


def export_dataset(session: Session, dataset_id: int) -> DatasetExport:
    """导出数据集样本的 CSV（提交标识 / 标签 / 时间 / 14 维特征）。"""
    dataset = _load_dataset(session, dataset_id)
    rows = _samples(session, dataset_id)
    feature_names: list[str] = []
    for row in rows:
        for name in row.features or {}:
            if name not in feature_names:
                feature_names.append(name)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["commit_hash", "is_defect_introducing", "committed_at", *feature_names])
    for row in rows:
        committed = "" if row.committed_at is None else _iso(row.committed_at)
        label = "" if row.is_defect_introducing is None else int(row.is_defect_introducing)
        features = row.features or {}
        writer.writerow(
            [row.commit_hash, label, committed, *[features.get(name, "") for name in feature_names]]
        )
    return DatasetExport(
        filename=f"dataset_{dataset.dataset_key}.csv",
        content=buffer.getvalue(),
        row_count=len(rows),
    )


def _iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat()
