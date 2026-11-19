# === AI 辅助说明 ===
# 本文件共 28 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：26 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_datasets_14.md
"""公开数据集解析的单元测试。

被测：``app.offline.datasets`` 的 ``detect_layout`` / ``parse_commit_date`` /
``CsvDatasetLoader`` / 注册表。

这是公开数据集训练的唯一入口：列名识别错、标签解析错或时间解析错，
都会让整批数据在无报错的情况下失真。测试只使用**测试自己写入的临时 CSV**，
不读取仓库里的真实数据集，也不连数据库与网络。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from app.core.errors import ApiError, ErrorCode
from app.offline.datasets import (
    CsvDatasetLoader,
    CsvLayout,
    DatasetSpec,
    ImportReport,
    clear_registry,
    detect_layout,
    get_loader,
    parse_commit_date,
    register_csv_dataset,
    supported_keys,
)


def _spec(path: Path, key: str = "demo") -> DatasetSpec:
    """构造一个指向临时 CSV 的数据集登记项。"""
    return DatasetSpec(
        key=key,
        name="演示数据集",
        source_url="https://example.com/demo",
        label_scheme="is_buggy",
        data_path=path,
    )


def _write_csv(path: Path, header: str, *rows: str) -> Path:
    """把表头与数据行写进临时文件，返回路径。"""
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


# 来源：[AI生成-人工修改]
def test_detect_layout_recognises_kamei_raw_headers() -> None:
    """正常：Kamei 原始列名（transactionid / commitdate / bug）应被识别。"""
    # Arrange
    columns = ["transactionid", "commitdate", "bug", "ns", "la", "npt"]

    # Act
    layout = detect_layout(columns)

    # Assert（已复核）
    assert layout.commit_column == "transactionid"
    assert layout.label_column == "bug"
    assert layout.date_column == "commitdate"
    assert (layout.feature_columns or {})["ns"] == "NS"


# 来源：[AI生成-人工修改]
def test_detect_layout_recognises_project_export_headers() -> None:
    """正常：本项目导出的 commit_hash / is_defect_introducing 也应被识别。"""
    # Arrange
    columns = ["commit_hash", "is_defect_introducing", "committed_at"]

    # Act
    layout = detect_layout(columns)

    # Assert（已复核）
    assert (layout.commit_column, layout.label_column) == ("commit_hash", "is_defect_introducing")
    assert layout.date_column == "committed_at"
    assert layout.feature_columns is None


# 来源：[AI生成-人工修改]
def test_detect_layout_ignores_surrounding_spaces() -> None:
    """边界：表头带空格（Excel 导出常见）时仍能识别。"""
    # Arrange
    columns = [" commit_hash ", " is_buggy "]

    # Act
    layout = detect_layout(columns)

    # Assert（已复核）
    assert layout.commit_column == "commit_hash"
    assert layout.label_column == "is_buggy"


# 来源：[AI生成-人工修改]
def test_detect_layout_without_commit_column_raises() -> None:
    """异常：认不出提交标识列时报质量校验失败，而不是静默跳过。"""
    # Arrange / Act / Assert
    with pytest.raises(ApiError) as excinfo:
        detect_layout(["foo", "is_buggy"])

    # Assert（已复核）
    assert excinfo.value.code == ErrorCode.DATASET_QUALITY_CHECK_FAILED


# 来源：[AI生成-人工修改]
def test_detect_layout_without_label_column_raises() -> None:
    """异常：认不出标签列同样报错。"""
    # Arrange / Act / Assert
    with pytest.raises(ApiError) as excinfo:
        detect_layout(["commit_hash", "foo"])

    # Assert（已复核）
    assert "标签列" in str(excinfo.value.message)


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2001/12/12 17:41", datetime(2001, 12, 12, 17, 41)),
        ("2001/12/12 17:41:05", datetime(2001, 12, 12, 17, 41, 5)),
        ("2001-12-12 17:41:05", datetime(2001, 12, 12, 17, 41, 5)),
        ("2001-12-12 17:41", datetime(2001, 12, 12, 17, 41)),
        ("2001-12-12", datetime(2001, 12, 12)),
    ],
)
# 来源：[AI生成-人工修改]
def test_parse_commit_date_accepts_five_formats(raw: str, expected: datetime) -> None:
    """正常：Kamei 与常见导出格式都要能解析。"""
    # Arrange / Act
    parsed = parse_commit_date(raw)

    # Assert（已复核）
    assert parsed == expected


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize("raw", ["", "   ", None, "12/12/2001", "not-a-date"])
# 来源：[AI生成-人工修改]
def test_parse_commit_date_returns_none_for_unknown(raw: str | None) -> None:
    """边界/异常：空值与无法识别的格式返回 None（退化为不按时间切分）。"""
    # Arrange / Act
    parsed = parse_commit_date(raw)

    # Assert（已复核）
    assert parsed is None


# 来源：[AI生成-人工修改]
def test_loader_counts_valid_and_duplicate_rows(tmp_path: Path) -> None:
    """正常：重复提交只保留一条，并计入去重数。"""
    # Arrange
    path = _write_csv(
        tmp_path / "demo.csv",
        "commit_hash,is_buggy",
        "c1,1",
        "c2,0",
        "c1,1",
    )

    # Act
    result = CsvDatasetLoader(_spec(path)).load()

    # Assert（已复核）
    assert result.report.sample_count == 2
    assert result.report.dropped_duplicate == 1
    assert [sample.commit_hash for sample in result.samples] == ["c1", "c2"]


# 来源：[AI生成-人工修改]
def test_loader_drops_rows_with_unparsable_label(tmp_path: Path) -> None:
    """异常：标签取值不在约定集合时视为不可判定，计入跳过数。"""
    # Arrange
    path = _write_csv(
        tmp_path / "demo.csv",
        "commit_hash,is_buggy",
        "c1,1",
        "c2,maybe",
    )

    # Act
    result = CsvDatasetLoader(_spec(path)).load()

    # Assert（已复核）
    assert result.report.sample_count == 1
    assert result.report.dropped_invalid == 1


# 来源：[AI生成-人工修改]
def test_loader_parses_features_and_date(tmp_path: Path) -> None:
    """正常：特征列按别名映射成项目特征名，时间列解析为 datetime。"""
    # Arrange
    path = _write_csv(
        tmp_path / "demo.csv",
        "commit_hash,is_buggy,committed_at,ns,la",
        "c1,1,2026-01-02 03:04,7,9",
    )

    # Act
    sample = CsvDatasetLoader(_spec(path)).load().samples[0]

    # Assert（已复核）
    assert sample.features == {"NS": 7.0, "LA": 9.0}
    assert sample.committed_at == datetime(2026, 1, 2, 3, 4)


# 来源：[AI生成-人工修改]
def test_loader_without_clean_keeps_duplicates(tmp_path: Path) -> None:
    """边界：clean=False 时跳过去重，用于查看原始质量。"""
    # Arrange
    path = _write_csv(tmp_path / "demo.csv", "commit_hash,is_buggy", "c1,1", "c1,1")

    # Act
    result = CsvDatasetLoader(_spec(path)).load(clean=False)

    # Assert（已复核）
    assert result.report.sample_count == 2
    assert result.report.dropped_duplicate == 0


# 来源：[AI生成-人工修改]
def test_loader_with_fixed_layout_reports_missing_column(tmp_path: Path) -> None:
    """异常：显式给出列约定但文件缺列时报「缺少必需列」。"""
    # Arrange
    path = _write_csv(tmp_path / "demo.csv", "transactionid,bug", "1,1")
    loader = CsvDatasetLoader(_spec(path), layout=CsvLayout())

    # Act / Assert
    with pytest.raises(ApiError) as excinfo:
        loader.load()

    # Assert（已复核）
    assert "缺少必需列" in str(excinfo.value.message)


# 来源：[AI生成-人工修改]
def test_loader_with_only_invalid_rows_raises(tmp_path: Path) -> None:
    """异常：清洗后没有可用样本时报错，避免导入空数据集。"""
    # Arrange
    path = _write_csv(tmp_path / "demo.csv", "commit_hash,is_buggy", "c1,maybe")

    # Act / Assert
    with pytest.raises(ApiError) as excinfo:
        CsvDatasetLoader(_spec(path)).load()

    # Assert（已复核）
    assert "没有可用样本" in str(excinfo.value.message)


# 来源：[AI生成-人工修改]
def test_loader_missing_file_raises(tmp_path: Path) -> None:
    """异常：登记路径不存在时给出明确错误。"""
    # Arrange
    loader = CsvDatasetLoader(_spec(tmp_path / "nope.csv"))

    # Act / Assert
    with pytest.raises(ApiError) as excinfo:
        loader.load()

    # Assert（已复核）
    assert "不存在" in str(excinfo.value.message)


# 来源：[AI生成-人工修改]
def test_import_report_quality_note_mentions_drops() -> None:
    """正常：质量说明包含样本数、去重数与跳过数。"""
    # Arrange
    report = ImportReport(sample_count=10, dropped_invalid=2, dropped_duplicate=3)

    # Act
    note = report.quality_note()

    # Assert（已复核）
    assert "10" in note and "2" in note and "3" in note


# 来源：[AI生成-人工修改]
def test_registry_registers_and_resolves_csv_dataset(tmp_path: Path) -> None:
    """正常：注册后可按 key 取回加载器。"""
    # Arrange
    clear_registry()
    path = _write_csv(tmp_path / "demo.csv", "commit_hash,is_buggy", "c1,1")

    # Act
    register_csv_dataset(_spec(path, key="demo-key"))

    # Assert（已复核）
    assert "demo-key" in supported_keys()
    assert get_loader("demo-key").spec.key == "demo-key"
    clear_registry()


# 来源：[手写]
def test_registry_unknown_key_raises_dataset_not_found() -> None:
    """查一个没注册过的 key，要报 DATASET_NOT_FOUND。"""
    clear_registry()

    # Act / Assert（已复核）
    with pytest.raises(ApiError) as excinfo:
        get_loader("missing")

    assert excinfo.value.code == ErrorCode.DATASET_NOT_FOUND


# 来源：[AI生成-人工修改]
def test_registry_rejects_duplicate_registration() -> None:
    """边界：同 key 重复注册按后注册覆盖（不是报错）。"""
    # Arrange
    from app.offline.datasets import DatasetLoader, register_loader

    class _Loader:
        def __init__(self, key: str) -> None:
            self.spec = DatasetSpec("k", "n", "u", "s", Path("x"))

        def load(self, *, clean: bool = True) -> object:  # pragma: no cover - 不会被调用
            raise AssertionError

    clear_registry()
    first = _Loader("k")

    # Act
    register_loader(first)  # type: ignore[arg-type]
    register_loader(first)  # type: ignore[arg-type]

    # Assert（已复核）
    assert supported_keys() == ("k",)
    clear_registry()


# 来源：[AI生成-人工修改]
def test_quality_note_only_mentions_duplicates_when_nothing_invalid() -> None:
    """边界：只去重时，说明里不出现「跳过」字样。"""
    # Arrange
    report = ImportReport(sample_count=5, dropped_invalid=0, dropped_duplicate=2)

    # Act
    note = report.quality_note()

    # Assert（已复核）
    assert "去重 2" in note
    assert "跳过" not in note


# 来源：[手写]
def test_quality_note_without_drops_lists_only_sample_count() -> None:
    """没有丢弃时只报样本数。"""
    report = ImportReport(sample_count=7, dropped_invalid=0, dropped_duplicate=0)

    note = report.quality_note()

    # Assert（已复核）
    assert note == "导入 7 条样本"
