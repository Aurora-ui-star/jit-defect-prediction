"""Alembic 迁移测试：迁移后表结构与设计文档一致。"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

import app.models  # noqa: F401 - 导入包以注册全部表元数据
from app.db.base import Base
from app.models.feature_vector import FEATURE_NAMES

BACKEND_DIR = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {
    "repository",
    "commit",
    "feature_vector",
    "model_run",
    "prediction",
    "dataset",
}

EXPECTED_INDEXES = {
    "commit": {"ix_commit_committed_at"},
    "model_run": {"ix_model_run_trained_at"},
    "prediction": {"ix_prediction_risk_probability"},
}


def _migrate(url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def test_migration_creates_expected_schema(tmp_path: Path) -> None:
    url = f"sqlite+pysqlite:///{(tmp_path / 'mig.db').as_posix()}"
    _migrate(url)

    engine = create_engine(url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert tables >= EXPECTED_TABLES
        assert "alembic_version" in tables

        for table, indexes in EXPECTED_INDEXES.items():
            found = {ix["name"] for ix in inspector.get_indexes(table)}
            assert indexes <= found, f"{table} 缺少索引 {indexes - found}"

        # feature_vector 必须包含设计文档定义的 14 项特征，以及特征集与语义向量
        columns = {c["name"] for c in inspector.get_columns("feature_vector")}
        assert set(FEATURE_NAMES) <= columns
        assert {"commit_id", "extracted_at", "feature_set", "semantic_vector"} <= columns

        # commit 必须包含缺陷类型（v0.2 新增）与模块列表（按模块风险分布用）
        commit_columns = {c["name"] for c in inspector.get_columns("commit")}
        assert "defect_type" in commit_columns
        assert "modules" in commit_columns
        assert "changed_lines" in commit_columns

        # dataset 表字段与设计文档「（6）dataset」一致
        dataset_columns = {c["name"] for c in inspector.get_columns("dataset")}
        assert {
            "dataset_key",
            "name",
            "source_url",
            "label_scheme",
            "sample_count",
            "quality_note",
            "imported_at",
        } <= dataset_columns

        # model_run 必须能承载 effort-unaware 四项指标与「模型 × 特征集」的区分（v0.3 补列）
        model_run_columns = {c["name"] for c in inspector.get_columns("model_run")}
        assert {"auc", "f1", "precision", "mcc"} <= model_run_columns
        assert {"recall_at_20pct_loc", "popt"} <= model_run_columns
        assert "feature_set" in model_run_columns
    finally:
        engine.dispose()


def test_migration_covers_every_orm_table(tmp_path: Path) -> None:
    """迁移建出的表必须与 ORM 元数据一一对应。

    `backend/alembic/env.py` 曾只导入 5 个模型，autogenerate 对其余表完全失明，
    「加了模型忘了写迁移」不会被任何测试发现——这里用集合相等把两边钉死。
    """
    url = f"sqlite+pysqlite:///{(tmp_path / 'mig_all.db').as_posix()}"
    _migrate(url)

    engine = create_engine(url)
    try:
        migrated = set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()

    orm_tables = set(Base.metadata.tables)
    assert migrated == orm_tables, (
        f"迁移缺少表：{sorted(orm_tables - migrated)}；迁移多出表：{sorted(migrated - orm_tables)}"
    )


def test_migration_downgrade_removes_tables(tmp_path: Path) -> None:
    url = f"sqlite+pysqlite:///{(tmp_path / 'mig2.db').as_posix()}"
    _migrate(url)

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.downgrade(cfg, "base")

    engine = create_engine(url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert not (EXPECTED_TABLES & tables)
    finally:
        engine.dispose()
