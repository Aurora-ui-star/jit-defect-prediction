"""公开缺陷数据集接入：DatasetLoader 插件、注册表与质量校验管线。

口径见本变更 design.md 的 D9 / D13。数据集原始文件不入库（见 AGENTS.md），
只登记来源与质量结论；「新增数据集 = 实现一个 DatasetLoader 并注册」。
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.repositories import DatasetRepo


@dataclass(frozen=True)
class DatasetSpec:
    """一个受支持数据集的登记信息与数据位置。"""

    key: str
    name: str
    source_url: str
    label_scheme: str
    data_path: Path


@dataclass(frozen=True)
class DatasetSample:
    """归一后的一条样本：提交标识 + 是否引入缺陷（+ 缺陷类型）。"""

    commit_hash: str
    is_defect_introducing: bool
    defect_type: str | None = None


@dataclass(frozen=True)
class ImportReport:
    """一次导入的质量结论。"""

    sample_count: int
    dropped_invalid: int
    dropped_duplicate: int

    def quality_note(self) -> str:
        parts = [f"导入 {self.sample_count} 条样本"]
        if self.dropped_duplicate:
            parts.append(f"去重 {self.dropped_duplicate} 条重复提交")
        if self.dropped_invalid:
            parts.append(f"跳过 {self.dropped_invalid} 条字段缺失或标签非法样本")
        return "；".join(parts)


@dataclass(frozen=True)
class ImportResult:
    """加载后的样本与质量结论。"""

    samples: tuple[DatasetSample, ...]
    report: ImportReport


class DatasetLoader(Protocol):
    """数据集插件接口：新增数据集只需实现本接口并注册（D13）。"""

    spec: DatasetSpec

    def load(self, *, clean: bool = True) -> ImportResult: ...


@dataclass(frozen=True)
class CsvLayout:
    """CSV 列约定：按列名定位，不依赖列顺序。"""

    commit_column: str = "commit_hash"
    label_column: str = "is_buggy"
    defect_type_column: str | None = "defect_type"
    label_true_values: tuple[str, ...] = ("1", "true", "yes", "buggy", "y", "defect")
    label_false_values: tuple[str, ...] = ("0", "false", "no", "clean", "n")
    encoding: str = "utf-8"


class CsvDatasetLoader:
    """通用 CSV 数据集加载器：负责列映射、标签一致性检查与去重。"""

    def __init__(self, spec: DatasetSpec, *, layout: CsvLayout | None = None) -> None:
        self.spec = spec
        self.layout = layout or CsvLayout()

    def load(self, *, clean: bool = True) -> ImportResult:
        """读取 CSV 并归一为样本；`clean=False` 时跳过去重。"""
        path = self.spec.data_path
        if not path.exists():
            raise ApiError(ErrorCode.DATASET_QUALITY_CHECK_FAILED, f"数据集文件不存在：{path}")
        with path.open(encoding=self.layout.encoding, newline="") as handle:
            reader = csv.DictReader(handle)
            columns = set(reader.fieldnames or ())
            required = {self.layout.commit_column, self.layout.label_column}
            if not required <= columns:
                missing = "、".join(sorted(required - columns))
                raise ApiError(
                    ErrorCode.DATASET_QUALITY_CHECK_FAILED, f"数据集缺少必需列：{missing}"
                )
            result = self._read_rows(reader, clean=clean)

        if clean and not result.samples:
            raise ApiError(ErrorCode.DATASET_QUALITY_CHECK_FAILED, "清洗后没有可用样本")
        return result

    def _read_rows(self, reader: Iterable[dict[str, str]], *, clean: bool) -> ImportResult:
        rows: list[DatasetSample] = []
        seen: set[str] = set()
        dropped_invalid = 0
        dropped_duplicate = 0
        for row in reader:
            commit_hash = (row.get(self.layout.commit_column) or "").strip()
            label = self._parse_label(row.get(self.layout.label_column))
            if not commit_hash or label is None:
                dropped_invalid += 1
                continue
            if clean and commit_hash in seen:
                dropped_duplicate += 1
                continue
            seen.add(commit_hash)
            rows.append(
                DatasetSample(
                    commit_hash=commit_hash,
                    is_defect_introducing=label,
                    defect_type=self._defect_type(row),
                )
            )
        return ImportResult(
            samples=tuple(rows),
            report=ImportReport(
                sample_count=len(rows),
                dropped_invalid=dropped_invalid,
                dropped_duplicate=dropped_duplicate,
            ),
        )

    def _parse_label(self, raw: str | None) -> bool | None:
        """按标签体系解析标签；取值不在约定集合内即视为不可判定。"""
        value = (raw or "").strip().lower()
        if value in self.layout.label_true_values:
            return True
        if value in self.layout.label_false_values:
            return False
        return None

    def _defect_type(self, row: dict[str, str]) -> str | None:
        column = self.layout.defect_type_column
        if not column:
            return None
        return (row.get(column) or "").strip() or None


_REGISTRY: dict[str, DatasetLoader] = {}


def register_loader(loader: DatasetLoader) -> None:
    """注册一个数据集插件；同 key 覆盖。"""
    _REGISTRY[loader.spec.key] = loader


def register_csv_dataset(spec: DatasetSpec, *, layout: CsvLayout | None = None) -> None:
    """按通用 CSV 约定注册数据集——「新增数据集」的入口（D13）。"""
    register_loader(CsvDatasetLoader(spec, layout=layout))


def supported_keys() -> tuple[str, ...]:
    """返回当前受支持的数据集标识。"""
    return tuple(sorted(_REGISTRY))


def get_loader(dataset_key: str) -> DatasetLoader:
    """按标识取插件；未注册即视为「标识不受支持」。"""
    try:
        return _REGISTRY[dataset_key]
    except KeyError as exc:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND) from exc


def clear_registry() -> None:
    """清空注册表（测试用）。"""
    _REGISTRY.clear()


def import_dataset(
    session: Session,
    dataset_key: str,
    *,
    name: str | None = None,
    source_url: str | None = None,
    label_scheme: str | None = None,
    clean: bool = True,
) -> Dataset:
    """导入一个受支持的公开数据集并登记（3.9 的业务逻辑 ①~④）。

    重复导入返回既有登记的提示；标识不受支持、质量校验未通过分别抛对应错误码。
    """
    existing = DatasetRepo(session).get_by_key(dataset_key)
    if existing is not None:
        raise ApiError(
            ErrorCode.DATASET_ALREADY_IMPORTED,
            f"该数据集已登记（{existing.sample_count} 条样本），请直接复用既有记录",
        )
    loader = get_loader(dataset_key)
    result = loader.load(clean=clean)
    dataset = DatasetRepo(session).upsert(
        Dataset(
            dataset_key=dataset_key,
            name=name or dataset_key,
            source_url=source_url or loader.spec.source_url,
            label_scheme=label_scheme or loader.spec.label_scheme,
            sample_count=result.report.sample_count,
            quality_note=result.report.quality_note(),
        )
    )
    session.commit()
    session.refresh(dataset)
    return dataset
