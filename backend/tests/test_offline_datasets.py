"""公开缺陷数据集接入测试（任务 3.9）。

覆盖：正常导入、非法标识、质量问题、重复导入四种情形。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.offline import (
    DatasetSpec,
    clear_registry,
    import_dataset,
    register_csv_dataset,
    supported_keys,
)
from app.repositories import DatasetRepo

KEY = "kamei2013_demo"


def _register(path: Path, key: str = KEY, **overrides: str) -> None:
    register_csv_dataset(
        DatasetSpec(
            key=key,
            name=overrides.get("name", "示例数据集"),
            source_url=overrides.get("source_url", "https://example.com/demo.csv"),
            label_scheme=overrides.get("label_scheme", "binary"),
            data_path=path,
        )
    )


@pytest.fixture()
def registry(tmp_path: Path):
    clear_registry()
    path = tmp_path / "demo.csv"
    path.write_text(
        "\n".join(
            [
                "commit_hash,is_buggy,defect_type",
                "aaa,1,空指针",
                "bbb,0,",
                "bbb,1,重复提交",  # 重复提交 → 去重
                "ccc,,",  # 标签缺失 → 跳过
                ",1,提交缺失",  # 提交缺失 → 跳过
                "ddd,false,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _register(path)
    yield path
    clear_registry()


def test_register_and_supported_keys(registry: Path) -> None:
    assert supported_keys() == (KEY,)


def test_import_dataset_cleans_and_registers(session: Session, registry: Path) -> None:
    dataset = import_dataset(session, KEY)

    assert dataset.dataset_key == KEY
    assert dataset.name == KEY  # name 缺省取 dataset_key
    assert dataset.label_scheme == "binary"
    assert dataset.source_url == "https://example.com/demo.csv"
    assert dataset.sample_count == 3  # aaa / bbb / ddd
    assert "去重 1" in dataset.quality_note
    assert "跳过 2" in dataset.quality_note
    assert DatasetRepo(session).count() == 1


def test_import_dataset_explicit_fields_override_spec(session: Session, registry: Path) -> None:
    dataset = import_dataset(
        session,
        KEY,
        name="Kamei 等 JIT 数据集",
        source_url="https://example.com/other.csv",
        label_scheme="defect_type",
    )

    assert dataset.name == "Kamei 等 JIT 数据集"
    assert dataset.source_url == "https://example.com/other.csv"
    assert dataset.label_scheme == "defect_type"


def test_import_without_clean_keeps_duplicates(session: Session, registry: Path) -> None:
    dataset = import_dataset(session, KEY, clean=False)

    assert dataset.sample_count == 4  # aaa / bbb / bbb / ddd


def test_import_unknown_key_raises_dataset_not_found(session: Session, registry: Path) -> None:
    with pytest.raises(ApiError) as error:
        import_dataset(session, "not_registered")

    assert error.value.code is ErrorCode.DATASET_NOT_FOUND
    assert DatasetRepo(session).count() == 0


def test_duplicate_import_raises_already_imported(session: Session, registry: Path) -> None:
    import_dataset(session, KEY)

    with pytest.raises(ApiError) as error:
        import_dataset(session, KEY)

    assert error.value.code is ErrorCode.DATASET_ALREADY_IMPORTED
    assert DatasetRepo(session).count() == 1


def test_missing_required_column_fails_quality_check(session: Session, tmp_path: Path) -> None:
    clear_registry()
    path = tmp_path / "bad.csv"
    path.write_text("sha,label\nabc,1\n", encoding="utf-8")
    _register(path, key="bad")

    with pytest.raises(ApiError) as error:
        import_dataset(session, "bad")

    assert error.value.code is ErrorCode.DATASET_QUALITY_CHECK_FAILED
    assert "commit_hash" in error.value.message
    assert DatasetRepo(session).count() == 0  # 不登记不完整的样本
    clear_registry()


def test_all_rows_invalid_fails_quality_check(session: Session, tmp_path: Path) -> None:
    clear_registry()
    path = tmp_path / "empty.csv"
    path.write_text("commit_hash,is_buggy\n,1\nabc,\n", encoding="utf-8")
    _register(path, key="empty")

    with pytest.raises(ApiError) as error:
        import_dataset(session, "empty")

    assert error.value.code is ErrorCode.DATASET_QUALITY_CHECK_FAILED
    assert DatasetRepo(session).count() == 0
    clear_registry()


def test_missing_file_fails_quality_check(session: Session, tmp_path: Path) -> None:
    clear_registry()
    _register(tmp_path / "nope.csv", key="gone")

    with pytest.raises(ApiError) as error:
        import_dataset(session, "gone")

    assert error.value.code is ErrorCode.DATASET_QUALITY_CHECK_FAILED
    clear_registry()
