"""启动期训练批次复位：内存 SQLite 跳过，文件型库需要执行。"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine

from app import main as main_module


def test_in_memory_sqlite_skips_recovery(monkeypatch) -> None:
    """内存 SQLite 每个进程都是空库，不存在上次遗留的 RUNNING 批次。"""
    memory_engine = create_engine("sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(main_module, "engine", memory_engine)
    try:
        assert main_module._needs_batch_recovery() is False
    finally:
        memory_engine.dispose()


def test_file_sqlite_needs_recovery(monkeypatch, tmp_path: Path) -> None:
    """文件型 SQLite 是本地 API + worker 联调的标准配置，重启后必须复位残留批次。"""
    file_engine = create_engine(f"sqlite+pysqlite:///{(tmp_path / 'jit.db').as_posix()}")
    monkeypatch.setattr(main_module, "engine", file_engine)
    try:
        assert main_module._needs_batch_recovery() is True
    finally:
        file_engine.dispose()
