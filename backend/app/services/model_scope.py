"""模型作用域的判定口径。

``model_run.repository_id`` 为空时既可能是全局模型，也可能是用公开数据集训出的
跨仓库模型，两者同值但用途不同；靠 ``config["scope"]`` 区分，避免数据集模型
被当成全局模型塞进每个仓库的评估页与预测下拉。
"""

from __future__ import annotations

from app.models.model_run import ModelRun

SCOPE_REPO = "repo"
SCOPE_GLOBAL = "global"
SCOPE_DATASET = "dataset"


def scope_of(model: ModelRun) -> str:
    """返回模型作用域：``repo``（本仓库训练）/ ``global``（全局兜底）/ ``dataset``。"""
    if model.repository_id is not None:
        return SCOPE_REPO
    config = model.config or {}
    if config.get("scope") == SCOPE_DATASET:
        return SCOPE_DATASET
    # 历史数据集模型没有写入 scope，但保留了 dataset_id / data_source；
    # 这些记录不能被当成全局兜底模型。
    if config.get("dataset_id") is not None or config.get("data_source") == "public_dataset":
        return SCOPE_DATASET
    return SCOPE_GLOBAL


def dataset_key_of(model: ModelRun) -> str | None:
    """数据集模型的来源数据集标识；其它作用域返回 ``None``。"""
    if scope_of(model) != SCOPE_DATASET:
        return None
    config = model.config or {}
    key = config.get("dataset_key")
    return str(key) if key else None


def batch_id_of(model: ModelRun) -> str | None:
    """模型所属训练批次；历史记录可能为空。"""
    return model.batch_id


__all__ = [
    "SCOPE_DATASET",
    "SCOPE_GLOBAL",
    "SCOPE_REPO",
    "batch_id_of",
    "dataset_key_of",
    "scope_of",
]
