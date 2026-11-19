"""公开缺陷数据集接入测试（任务 3.9）。

覆盖：正常导入、非法标识、质量问题、重复导入四种情形。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.dataset_sample import DatasetSample as DatasetSampleRow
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
    dataset, report = import_dataset(session, KEY)

    assert dataset.dataset_key == KEY
    assert dataset.name == KEY  # name 缺省取 dataset_key
    assert dataset.label_scheme == "binary"
    assert dataset.source_url == "https://example.com/demo.csv"
    assert dataset.sample_count == 3  # aaa / bbb / ddd
    assert "去重 1" in dataset.quality_note
    assert "跳过 2" in dataset.quality_note
    assert dataset.rows_total == 6
    assert dataset.rows_invalid == 2
    assert dataset.rows_duplicate == 1
    assert dataset.positives == 1
    assert report.sample_count == 3
    assert DatasetRepo(session).count() == 1
    stored = session.query(DatasetSampleRow).filter_by(dataset_id=dataset.id).all()
    assert {row.commit_hash for row in stored} == {"aaa", "bbb", "ddd"}
    assert {row.commit_hash: row.defect_type for row in stored}["aaa"] == "空指针"


def test_import_dataset_explicit_fields_override_spec(session: Session, registry: Path) -> None:
    dataset, _ = import_dataset(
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
    dataset, _ = import_dataset(session, KEY, clean=False)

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
    path.write_text("ident,value\nabc,1\n", encoding="utf-8")
    _register(path, key="bad")

    with pytest.raises(ApiError) as error:
        import_dataset(session, "bad")

    assert error.value.code is ErrorCode.DATASET_QUALITY_CHECK_FAILED
    assert "commit_hash" in error.value.message
    assert DatasetRepo(session).count() == 0  # 不登记不完整的样本
    clear_registry()


def test_import_kamei_layout_maps_project_time_and_features(
    session: Session, tmp_path: Path
) -> None:
    clear_registry()
    path = tmp_path / "kamei.csv"
    path.write_text(
        "transactionid,commitdate,ns,nm,nf,entropy,la,ld,lt,fix,ndev,pd,npt,exp,rexp,sexp,bug,project\n"
        "3,2001/12/12 17:41,1,1,3,0.579380164,0.0936,0,480.67,1,14,596,0.66,143,133.5,129,1,bugzilla\n",
        encoding="utf-8",
    )
    _register(path, key="kamei_raw")

    dataset, report = import_dataset(session, "kamei_raw")

    row = session.query(DatasetSampleRow).filter_by(dataset_id=dataset.id).one()
    assert report.sample_count == 1
    assert row.commit_hash == "3"
    assert row.source_project == "bugzilla"
    assert row.committed_at == datetime(2001, 12, 12, 17, 41)
    assert row.features is not None
    assert row.features["f1_ns"] == 1
    assert row.features["f2_nd"] == 1
    assert row.features["f10_age"] == 596
    assert row.features["f14_nuc"] == 0.66
    clear_registry()


def test_parse_commit_date_accepts_iso_format() -> None:
    """本系统导出的合并 CSV 用 ISO 时间，不能因为格式差异丢掉提交时间。"""
    from app.offline.datasets import parse_commit_date

    assert parse_commit_date("2001-12-12T17:41:00") == datetime(2001, 12, 12, 17, 41)
    assert parse_commit_date("2001/12/12 17:41") == datetime(2001, 12, 12, 17, 41)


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
