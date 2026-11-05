"""内置公开数据集登记测试（API-07 前端化配套）。"""

from __future__ import annotations

from pathlib import Path

from app.offline import clear_registry, supported_keys
from app.offline.builtin_datasets import (
    builtin_specs,
    register_builtin_datasets,
)


def test_builtin_specs_point_to_datasets_dir(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JIT_DATASETS_DIR", str(tmp_path))

    specs = builtin_specs()

    assert {spec.key for spec in specs} == {"kamei2013_jit", "jit_defects4j"}
    assert all(spec.data_path.parent == tmp_path for spec in specs)
    assert all(spec.label_scheme for spec in specs)


def test_register_builtin_datasets_is_idempotent() -> None:
    clear_registry()
    try:
        register_builtin_datasets()
        register_builtin_datasets()

        assert {"kamei2013_jit", "jit_defects4j"} <= set(supported_keys())
    finally:
        clear_registry()
