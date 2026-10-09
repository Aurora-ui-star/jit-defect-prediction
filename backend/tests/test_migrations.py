"""Alembic 迁移测试：迁移后表结构与设计文档一致。"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.models.feature_vector import FEATURE_NAMES

BACKEND_DIR = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {
    "repository",
    "commit",
    "feature_vector",
    "model_run",
    "prediction",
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

        # feature_vector 必须包含设计文档定义的 14 项特征
        columns = {c["name"] for c in inspector.get_columns("feature_vector")}
        assert set(FEATURE_NAMES) <= columns
        assert {"commit_id", "extracted_at"} <= columns
    finally:
        engine.dispose()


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
