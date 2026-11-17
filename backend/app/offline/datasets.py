"""公开缺陷数据集接入：DatasetLoader 插件、注册表与质量校验管线。

口径见本变更 design.md 的 D9 / D13。数据集原始文件不入库（见 AGENTS.md），
只登记来源与质量结论；「新增数据集 = 实现一个 DatasetLoader 并注册」。
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample as DatasetSampleRow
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
    """归一后的一条样本：提交标识 + 标签（+ 项目、时间、缺陷类型与 14 维特征）。"""

    commit_hash: str
    is_defect_introducing: bool
    defect_type: str | None = None
    source_project: str | None = None
    committed_at: datetime | None = None
    features: dict[str, float] | None = None


@dataclass(frozen=True)
class ImportReport:
    """一次导入的质量结论。"""

    rows_total: int
    sample_count: int
    dropped_invalid: int
    dropped_duplicate: int
    positives: int

    def quality_note(self) -> str:
        parts = [f"导入 {self.sample_count} 条样本"]
        if self.rows_total and self.rows_total != self.sample_count:
            parts.append(f"原始 {self.rows_total} 行")
        if self.sample_count:
            parts.append(f"正例 {self.positives}（{self.positives / self.sample_count:.1%}）")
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
    #: 公开数据集常见别名；解析时按顺序取第一个存在的列。
    commit_aliases: tuple[str, ...] = ("commit", "commit_id", "sha", "hash", "transactionid")
    label_column: str = "is_buggy"
    label_aliases: tuple[str, ...] = ("is_defect_introducing", "buggy", "label", "bug")
    defect_type_column: str = "defect_type"
    defect_type_aliases: tuple[str, ...] = ("bug_type", "type")
    project_column: str = "project"
    project_aliases: tuple[str, ...] = ("project_name", "repo", "module")
    date_column: str = "committed_at"
    date_aliases: tuple[str, ...] = ("commitdate", "commit_date", "date")
    label_true_values: tuple[str, ...] = ("1", "true", "yes", "buggy", "y", "defect")
    label_false_values: tuple[str, ...] = ("0", "false", "no", "clean", "n")
    encoding: str = "utf-8"


#: Kamei 14 维特征在公开数据集里的常见列名；键与后端 FEATURE_NAMES 一致。
FEATURE_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "f1_ns": ("ns",),
    # Kamei 原始数据用 nm 表示修改的模块/目录数。
    "f2_nd": ("nd", "nm"),
    "f3_nf": ("nf",),
    "f4_entropy": ("entropy",),
    "f5_la": ("la",),
    "f6_ld": ("ld",),
    "f7_lt": ("lt",),
    "f8_fix": ("fix",),
    "f9_ndev": ("ndev",),
    # 原始数据用 pd（proportion of days）表示 AGE。
    "f10_age": ("age", "pd"),
    "f11_sexp": ("sexp",),
    "f12_rexp": ("rexp",),
    "f13_exp": ("exp",),
    # 原始数据用 npt（number of prior transactions）表示 NUC。
    "f14_nuc": ("nuc", "npt"),
}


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
            headers = {
                self._normalize_header(name): name for name in (reader.fieldnames or ()) if name
            }
            commit_column = self._resolve_column(
                headers, self.layout.commit_column, self.layout.commit_aliases
            )
            label_column = self._resolve_column(
                headers, self.layout.label_column, self.layout.label_aliases
            )
            missing = [
                expected
                for expected, actual in (
                    (self.layout.commit_column, commit_column),
                    (self.layout.label_column, label_column),
                )
                if actual is None
            ]
            if missing:
                raise ApiError(
                    ErrorCode.DATASET_QUALITY_CHECK_FAILED,
                    f"数据集缺少必需列：{'、'.join(missing)}",
                )
            defect_type_column = self._resolve_column(
                headers,
                self.layout.defect_type_column,
                self.layout.defect_type_aliases,
                required=False,
            )
            project_column = self._resolve_column(
                headers,
                self.layout.project_column,
                self.layout.project_aliases,
                required=False,
            )
            date_column = self._resolve_column(
                headers,
                self.layout.date_column,
                self.layout.date_aliases,
                required=False,
            )
            feature_columns = {
                key: actual
                for key, aliases in FEATURE_COLUMN_ALIASES.items()
                if (
                    actual := self._resolve_column(headers, aliases[0], aliases[1:], required=False)
                )
            }
            result = self._read_rows(
                reader,
                clean=clean,
                commit_column=commit_column,
                label_column=label_column,
                defect_type_column=defect_type_column,
                project_column=project_column,
                date_column=date_column,
                feature_columns=feature_columns,
            )

        if clean and not result.samples:
            raise ApiError(ErrorCode.DATASET_QUALITY_CHECK_FAILED, "清洗后没有可用样本")
        return result

    @staticmethod
    def _normalize_header(name: str) -> str:
        return name.strip().lstrip("\ufeff").lower()

    @staticmethod
    def _resolve_column(
        headers: dict[str, str],
        primary: str,
        aliases: tuple[str, ...],
        *,
        required: bool = True,
    ) -> str | None:
        """按「主列名 → 别名」顺序返回真实表头；required=False 时允许缺列。"""
        for candidate in (primary, *aliases):
            actual = headers.get(candidate.strip().lower())
            if actual is not None:
                return actual
        if required:
            return None
        return None

    def _read_rows(
        self,
        reader: Iterable[dict[str, str]],
        *,
        clean: bool,
        commit_column: str | None,
        label_column: str | None,
        defect_type_column: str | None,
        project_column: str | None,
        date_column: str | None,
        feature_columns: dict[str, str],
    ) -> ImportResult:
        rows: list[DatasetSample] = []
        seen: set[str] = set()
        rows_total = 0
        dropped_invalid = 0
        dropped_duplicate = 0
        positives = 0
        for row in reader:
            rows_total += 1
            commit_hash = (row.get(commit_column) or "").strip() if commit_column else ""
            label = self._parse_label(row.get(label_column)) if label_column else None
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
                    defect_type=self._defect_type(row, defect_type_column),
                    source_project=(row.get(project_column) or "").strip() or None
                    if project_column
                    else None,
                    committed_at=self._parse_datetime(
                        row.get(date_column) if date_column else None
                    ),
                    features=self._parse_features(row, feature_columns),
                )
            )
            if label:
                positives += 1
        return ImportResult(
            samples=tuple(rows),
            report=ImportReport(
                rows_total=rows_total,
                sample_count=len(rows),
                dropped_invalid=dropped_invalid,
                dropped_duplicate=dropped_duplicate,
                positives=positives,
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

    def _defect_type(self, row: dict[str, str], column: str | None) -> str | None:
        if not column:
            return None
        return (row.get(column) or "").strip() or None

    @staticmethod
    def _parse_datetime(raw: str | None) -> datetime | None:
        """解析公开数据集常见的提交时间格式；无法识别时返回 None。"""
        value = (raw or "").strip()
        if not value:
            return None
        for fmt in ("%Y/%m/%d %H:%M", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    @staticmethod
    def _parse_features(row: dict[str, str], columns: dict[str, str]) -> dict[str, float] | None:
        """把公开数据集自带的 14 维特征解析成统一键；缺列或缺值时跳过。"""
        features: dict[str, float] = {}
        for key, column in columns.items():
            raw = (row.get(column) or "").strip()
            if not raw:
                continue
            if key == "f8_fix":
                features[key] = 1.0 if raw.lower() in ("1", "true", "yes", "y") else 0.0
                continue
            try:
                features[key] = float(raw)
            except ValueError:
                continue
        return features or None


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


def available_specs() -> tuple[DatasetSpec, ...]:
    """返回当前注册的数据集登记信息，供前端提前判断文件是否就绪。"""
    return tuple(loader.spec for _, loader in sorted(_REGISTRY.items()))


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
) -> tuple[Dataset, ImportReport]:
    """导入一个受支持的公开数据集，落库样本并返回质量报告。

    与 CSV 上传共用 ``dataset_sample`` 表，因此导入后可以浏览样本、
    统计标签分布，并在提交哈希匹配时直接作为训练标签来源。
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
            rows_total=result.report.rows_total,
            rows_invalid=result.report.dropped_invalid,
            rows_duplicate=result.report.dropped_duplicate,
            positives=result.report.positives,
            quality_note=result.report.quality_note(),
        )
    )
    rows = [
        {
            "dataset_id": dataset.id,
            "commit_hash": sample.commit_hash,
            "is_defect_introducing": sample.is_defect_introducing,
            "defect_type": sample.defect_type,
            "source_project": sample.source_project,
            "committed_at": sample.committed_at,
            "features": sample.features,
        }
        for sample in result.samples
    ]
    # 公开数据集可能到 20 万行，分批 bulk insert 避免 ORM 单条 flush 过慢。
    for start in range(0, len(rows), 5000):
        session.bulk_insert_mappings(DatasetSampleRow, rows[start : start + 5000])
    session.commit()
    session.refresh(dataset)
    return dataset, result.report
