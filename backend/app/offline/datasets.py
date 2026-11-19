"""公开缺陷数据集接入：DatasetLoader 插件、注册表与质量校验管线。

口径见本变更 design.md 的 D9 / D13。数据集原始文件不入库（见 AGENTS.md），
只登记来源与质量结论；「新增数据集 = 实现一个 DatasetLoader 并注册」。
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample as DatasetSampleRow
from app.offline.features import FEATURE_TO_COLUMN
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
    """归一后的一条样本：提交标识 + 是否引入缺陷（+ 缺陷类型、时间与自带特征）。

    ``features`` 只在数据集自带特征列时非空；Kamei JIT 这类数据集可直接用它训练，
    不需要依附任何仓库。
    """

    commit_hash: str
    is_defect_introducing: bool
    defect_type: str | None = None
    source_project: str | None = None
    committed_at: datetime | None = None
    features: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class ImportReport:
    """一次导入的质量结论。"""

    sample_count: int
    dropped_invalid: int
    dropped_duplicate: int
    rows_total: int = 0
    positives: int = 0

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


#: Kamei 14 维特征在各数据集里的原始列名（公开数据集与导出 CSV 通用）。
FEATURE_ALIASES: dict[str, str] = {
    "ns": "NS",
    "nm": "ND",
    "nf": "NF",
    "entropy": "Entropy",
    "la": "LA",
    "ld": "LD",
    "lt": "LT",
    "fix": "FIX",
    "ndev": "NDEV",
    "pd": "AGE",
    "sexp": "SEXP",
    "rexp": "REXP",
    "exp": "EXP",
    "npt": "NUC",
}

#: 提交标识列：`transactionid` 是 Kamei 原始数据里的提交编号。
_COMMIT_ALIASES: tuple[str, ...] = ("commit_hash", "transactionid", "commit")
#: 标签列：原始 Kamei 用 `bug`，本项目导出用 `is_buggy`，上传卡用 `is_defect_introducing`。
_LABEL_ALIASES: tuple[str, ...] = ("is_buggy", "is_defect_introducing", "bug")
#: 提交时间列：原始 Kamei 用 `commitdate`。
_DATE_ALIASES: tuple[str, ...] = ("committed_at", "commitdate", "commit_date", "date")
#: 公开数据集的项目列：合并版 Kamei 用它区分 bugzilla / jdt 等项目。
_PROJECT_ALIASES: tuple[str, ...] = ("source_project", "project", "project_name", "repo")


def detect_layout(columns: Iterable[str]) -> CsvLayout:
    """按表头自动识别列约定，让原始数据集 CSV 不必先加工成固定格式。

    只要求能认出提交标识与标签；时间列与特征列有就顺手认下，
    没有则退化为「仅登记标签」的数据集（不能独立训练，但能导入与统计）。
    """
    present = {str(column).strip() for column in columns}
    commit = next((name for name in _COMMIT_ALIASES if name in present), None)
    if commit is None:
        raise ApiError(
            ErrorCode.DATASET_QUALITY_CHECK_FAILED,
            "无法识别提交标识列，请提供 commit_hash 或 transactionid",
        )
    label = next((name for name in _LABEL_ALIASES if name in present), None)
    if label is None:
        raise ApiError(
            ErrorCode.DATASET_QUALITY_CHECK_FAILED,
            "无法识别标签列，请提供 is_buggy、is_defect_introducing 或 bug",
        )
    date = next((name for name in _DATE_ALIASES if name in present), None)
    project = next((name for name in _PROJECT_ALIASES if name in present), None)
    features = {column: name for column, name in FEATURE_ALIASES.items() if column in present}
    return CsvLayout(
        commit_column=commit,
        label_column=label,
        defect_type_column="defect_type" if "defect_type" in present else None,
        date_column=date,
        project_column=project,
        feature_columns=features or None,
    )


@dataclass(frozen=True)
class CsvLayout:
    """CSV 列约定：按列名定位，不依赖列顺序。"""

    commit_column: str = "commit_hash"
    label_column: str = "is_buggy"
    defect_type_column: str | None = "defect_type"
    #: 项目/仓库列；合并版公开数据集用它区分来源项目
    project_column: str | None = None
    #: 提交时间列；给出后才能按时间切分训练/测试集
    date_column: str | None = None
    #: 特征列映射：CSV 列名 → 本项目特征名（如 ``{"ns": "NS"}``）
    feature_columns: Mapping[str, str] | None = None
    label_true_values: tuple[str, ...] = ("1", "true", "yes", "buggy", "y", "defect")
    label_false_values: tuple[str, ...] = ("0", "false", "no", "clean", "n")
    encoding: str = "utf-8"


class CsvDatasetLoader:
    """通用 CSV 数据集加载器：负责列映射、标签一致性检查与去重。

    ``layout`` 为空时按表头自动识别（`detect_layout`），因此原始数据集 CSV
    （如 Kamei 每个项目一份的 ``jdt.csv``）可以直接导入，不必先手工加工。
    """

    def __init__(self, spec: DatasetSpec, *, layout: CsvLayout | None = None) -> None:
        self.spec = spec
        self.layout = layout

    def load(self, *, clean: bool = True) -> ImportResult:
        """读取 CSV 并归一为样本；`clean=False` 时跳过去重。"""
        path = self.spec.data_path
        if not path.exists():
            raise ApiError(ErrorCode.DATASET_QUALITY_CHECK_FAILED, f"数据集文件不存在：{path}")
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            columns = set(reader.fieldnames or ())
            layout = self.layout or detect_layout(columns)
            required = {layout.commit_column, layout.label_column}
            if not required <= columns:
                missing = "、".join(sorted(required - columns))
                raise ApiError(
                    ErrorCode.DATASET_QUALITY_CHECK_FAILED, f"数据集缺少必需列：{missing}"
                )
            result = self._read_rows(reader, clean=clean, layout=layout)

        if clean and not result.samples:
            raise ApiError(ErrorCode.DATASET_QUALITY_CHECK_FAILED, "清洗后没有可用样本")
        return result

    def _read_rows(
        self, reader: Iterable[dict[str, str]], *, clean: bool, layout: CsvLayout
    ) -> ImportResult:
        rows: list[DatasetSample] = []
        seen: set[str] = set()
        dropped_invalid = 0
        dropped_duplicate = 0
        positives = 0
        rows_total = 0
        for row in reader:
            rows_total += 1
            commit_hash = (row.get(layout.commit_column) or "").strip()
            label = self._parse_label(row.get(layout.label_column), layout)
            if not commit_hash or label is None:
                dropped_invalid += 1
                continue
            if clean and commit_hash in seen:
                dropped_duplicate += 1
                continue
            seen.add(commit_hash)
            if label:
                positives += 1
            rows.append(
                DatasetSample(
                    commit_hash=commit_hash,
                    is_defect_introducing=label,
                    defect_type=self._defect_type(row, layout),
                    source_project=self._source_project(row, layout),
                    committed_at=self._committed_at(row, layout),
                    features=self._features(row, layout),
                )
            )
        return ImportResult(
            samples=tuple(rows),
            report=ImportReport(
                sample_count=len(rows),
                dropped_invalid=dropped_invalid,
                dropped_duplicate=dropped_duplicate,
                rows_total=rows_total,
                positives=positives,
            ),
        )

    def _parse_label(self, raw: str | None, layout: CsvLayout) -> bool | None:
        """按标签体系解析标签；取值不在约定集合内即视为不可判定。"""
        value = (raw or "").strip().lower()
        if value in layout.label_true_values:
            return True
        if value in layout.label_false_values:
            return False
        return None

    def _defect_type(self, row: dict[str, str], layout: CsvLayout) -> str | None:
        column = layout.defect_type_column
        if not column:
            return None
        return (row.get(column) or "").strip() or None

    def _source_project(self, row: dict[str, str], layout: CsvLayout) -> str | None:
        column = layout.project_column
        if not column:
            return None
        return (row.get(column) or "").strip() or None

    def _committed_at(self, row: dict[str, str], layout: CsvLayout) -> datetime | None:
        """解析提交时间列；缺列或格式不认识时返回 None（无法按时间切分）。"""
        column = layout.date_column
        if not column:
            return None
        return parse_commit_date(row.get(column))

    def _features(self, row: dict[str, str], layout: CsvLayout) -> dict[str, float]:
        """按 ``feature_columns`` 映射解析特征；非法值按 0.0 处理。"""
        mapping = layout.feature_columns or {}
        features: dict[str, float] = {}
        for column, name in mapping.items():
            try:
                value = float(str(row.get(column) or "0").strip() or 0.0)
            except ValueError:
                value = 0.0
            # 同时写入两种口径：训练链路用 NS，dataset_sample 持久化用 f1_ns。
            features[name] = value
            features[FEATURE_TO_COLUMN.get(name, name)] = value
        return features


#: 公开数据集里常见的提交时间写法（Kamei 用 ``2001/12/12 17:41``）。
_DATE_FORMATS: tuple[str, ...] = (
    "%Y/%m/%d %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


def parse_commit_date(raw: str | None) -> datetime | None:
    """解析提交时间；空值或无法识别的格式返回 ``None``。"""
    value = (raw or "").strip()
    if not value:
        return None
    # 本系统导出的合并 CSV 用 ISO 格式（2001-12-12T17:41:00），
    # 也可能带时区或 Z 后缀，优先交给 fromisoformat。
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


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
    """返回当前注册的数据集清单，供「可导入公开数据集」接口展示。"""
    return tuple(loader.spec for loader in _REGISTRY.values())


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

    与 CSV 上传共用 ``dataset_sample`` 表，因此导入后可以浏览样本、统计标签分布，
    并在提交哈希匹配时直接作为训练标签来源。重复导入、标识不受支持、质量校验
    未通过分别抛对应错误码。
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
            "features": sample.features or None,
        }
        for sample in result.samples
    ]
    # 公开数据集可能到 20 万行，分批 bulk insert 避免 ORM 单条 flush 过慢。
    for start in range(0, len(rows), 5000):
        session.bulk_insert_mappings(DatasetSampleRow, rows[start : start + 5000])
    session.commit()
    session.refresh(dataset)
    return dataset, result.report
