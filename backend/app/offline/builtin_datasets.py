"""内置公开数据集登记（API-07 前端化配套）。

原始 CSV 不入库（见 AGENTS.md），这里只登记数据集的来源与标签口径，
数据文件放在仓库根目录的 `datasets/` 下（该目录已在 `.gitignore` 中忽略）：

    datasets/kamei2013_jit.csv
    datasets/jit_defects4j.csv

文件不存在时导入接口会返回 `DATASET_QUALITY_CHECK_FAILED` 并说明缺哪个文件，
前端据此提示用户先放置数据文件。容器内可通过 `JIT_DATASETS_DIR` 指到挂载目录。
"""

from __future__ import annotations

import os
from pathlib import Path

from app.offline.datasets import (
    CsvDatasetLoader,
    DatasetSpec,
    register_loader,
    supported_keys,
)


def _datasets_dir() -> Path:
    """数据文件目录：优先取 `JIT_DATASETS_DIR`，否则用仓库根目录的 `datasets/`。"""
    configured = os.environ.get("JIT_DATASETS_DIR")
    if configured:
        return Path(configured)
    # app/offline/builtin_datasets.py -> 仓库根目录
    return Path(__file__).resolve().parents[3] / "datasets"


LABEL_SCHEME = "is_buggy：1=引入缺陷，0=未引入"


def builtin_specs() -> tuple[DatasetSpec, ...]:
    """返回内置数据集的登记信息（每次按当前目录解析，便于测试与容器覆盖）。"""
    root = _datasets_dir()
    return (
        DatasetSpec(
            key="kamei2013_jit",
            name="Kamei JIT (2013)",
            source_url="https://doi.org/10.1109/TSE.2012.70",
            label_scheme=LABEL_SCHEME,
            data_path=root / "kamei2013_jit.csv",
        ),
        DatasetSpec(
            key="jit_defects4j",
            name="JIT-Defects4J",
            source_url="https://github.com/awsm-research/JIT-Defects4J",
            label_scheme=LABEL_SCHEME,
            data_path=root / "jit_defects4j.csv",
        ),
    )


def register_builtin_datasets() -> None:
    """注册内置数据集；已注册的 key 不覆盖（测试可自行注册同名插件）。"""
    existing = set(supported_keys())
    for spec in builtin_specs():
        if spec.key not in existing:
            register_loader(CsvDatasetLoader(spec))
