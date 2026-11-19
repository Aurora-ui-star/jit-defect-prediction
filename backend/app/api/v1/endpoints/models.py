"""API-06 查询模型评估结果（任务 7.6）。

返回全部 ``model_run`` 记录的名称、类型、特征集、训练时间与各项评估指标，
并以 ``is_active`` 标识当前生效模型，供趋势看板 / 模型对比页横向比较。
契约见《产品设计文档》2.8。
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.model_run import ModelRun
from app.services.dataset_model import start_dataset_training
from app.services.global_model import train_global_model
from app.services.model_management import delete_model
from app.services.model_metrics import metrics_for_run
from app.services.model_runs import list_model_evaluations
from app.services.model_scope import SCOPE_DATASET, SCOPE_GLOBAL, dataset_key_of, scope_of

router = APIRouter(tags=["models"])

DbSession = Annotated[Session, Depends(get_db)]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


# 合法指标键，顺序即序列化顺序；与前端 `MetricKey` 保持一致。
METRIC_KEYS: tuple[str, ...] = (
    "auc",
    "f1",
    "precision",
    "mcc",
    "recall_at_20pct_loc",
    "popt",
)
VALID_METRICS: frozenset[str] = frozenset(METRIC_KEYS)


def parse_metrics(raw: str | None) -> set[str] | None:
    """解析 ``metrics`` 查询参数（逗号分隔的指标键名）。

    返回 ``None`` 表示未指定——返回全部指标，保持向后兼容；
    否则返回去重后的键名集合。非法键名抛 :class:`ApiError`（INVALID_METRIC），
    与非法 ``feature_set`` 报 INVALID_FEATURE_SET 的口径一致，不静默忽略。
    """
    if raw is None:
        return None
    keys = [part.strip() for part in raw.split(",") if part.strip()]
    invalid = sorted({key for key in keys if key not in VALID_METRICS})
    if invalid:
        raise ApiError(
            ErrorCode.INVALID_METRIC,
            f"非法指标名：{', '.join(invalid)}（可选：{', '.join(METRIC_KEYS)}）",
        )
    return set(keys)


def _model_payload(
    model: ModelRun,
    selected: set[str] | None = None,
    computed: dict | None = None,
) -> dict:
    """把一条模型记录序列化为 API-06 列表项。

    指标可能为 NULL（训练失败或尚未评估），原样返回 ``null`` 而不是省略字段，
    前端才能区分「没有这个指标」与「接口漏了这个字段」。

    ``selected`` 指定时只返回勾选的指标字段，其余指标字段省略（而非置 null）；
    固定字段（id / name / model_type / feature_set / trained_at / is_active）始终返回。

    ``computed`` 是按仓库当前阈值读时重算的 F1 / Precision / Recall（C8）；
    ``recall`` / ``threshold`` 不是可勾选的指标列，只要传了 ``computed`` 就返回，
    历史记录（无测试集打分）为 ``null``。
    """
    values = {key: getattr(model, key) for key in METRIC_KEYS}
    payload = {
        "id": model.id,
        "name": model.name,
        "model_type": model.model_type,
        "feature_set": model.feature_set,
        "trained_at": _iso(model.trained_at),
    }
    config = model.config or {}
    scope = scope_of(model)
    # 历史模型（早于 data_source 字段）没有该配置，按作用域推断，
    # 避免数据集模型被前端归到「全局兜底」。
    source = config.get("data_source")
    if source is None:
        if scope == SCOPE_DATASET:
            source = "public_dataset"
        elif scope == SCOPE_GLOBAL:
            source = "global"
        else:
            source = "repository"
    payload["data_source"] = source
    payload["dataset_id"] = config.get("dataset_id")
    payload["dataset_name"] = config.get("dataset_name") or (
        config.get("dataset_key") if scope == SCOPE_DATASET else None
    )
    if computed is not None:
        values["f1"] = computed["f1"]
        values["precision"] = computed["precision"]
        payload["recall"] = computed["recall"]
        payload["threshold"] = computed["threshold"]
    for key in METRIC_KEYS:
        if selected is None or key in selected:
            payload[key] = values[key]
    payload["is_active"] = model.is_active
    payload["repository_id"] = model.repository_id
    # 作用域：仓库模型 / 全局模型 / 数据集模型。前端据此分组展示，
    # 避免把数据集模型当成全局模型塞进每个仓库的评估页。
    payload["scope"] = scope
    payload["dataset_key"] = dataset_key_of(model)
    payload["batch_id"] = model.batch_id
    return payload


@router.get("/models", summary="查询模型评估结果")
def list_models(
    db: DbSession,
    metrics: Annotated[
        str | None, Query(description="逗号分隔的指标键名，如 auc,mcc；不传返回全部")
    ] = None,
) -> dict:
    """返回全部模型记录，按 AUC 降序排列，并标识当前生效模型（API-06）。

    ``metrics`` 可指定只返回部分指标列（如 ``auc,mcc``），不传则返回全部。
    空库时返回 ``{"total": 0, "items": []}``，不报错。
    """
    selected = parse_metrics(metrics)
    models = list_model_evaluations(db)
    return success(
        {
            "total": len(models),
            "items": [
                _model_payload(model, selected, metrics_for_run(db, model)) for model in models
            ],
        }
    )


class GlobalTrainRequest(BaseModel):
    """全局模型训练请求：用所有仓库的样本训练跨仓库兜底模型。"""

    feature_set: str = Field(default="kamei14", max_length=40)
    models: list[str] | None = None
    train_ratio: float = 0.8
    epochs: int | None = None
    learning_rate: float | None = None
    hidden: int | None = None


@router.post("/models/global", summary="训练全局模型")
def train_global(payload: GlobalTrainRequest, db: DbSession) -> dict:
    """用所有仓库的已标注样本训练全局模型，训练完成后最优者自动生效。"""
    return success(train_global_model(db, payload.model_dump()))


class DatasetTrainRequest(BaseModel):
    """公开数据集训练请求：用数据集自带的特征与标签训练跨仓库模型。"""

    dataset_id: int = Field(ge=1)
    models: list[str] | None = None
    train_ratio: float = 0.8
    #: 深度模型的轮数/学习率/隐层；不传则用小一档的默认值（见 dataset_model）
    epochs: int | None = Field(default=None, ge=1, le=200)
    learning_rate: float | None = Field(default=None, gt=0, le=1)
    hidden: int | None = Field(default=None, ge=8, le=256)


@router.post("/models/dataset", summary="用公开数据集训练模型")
def train_dataset(payload: DatasetTrainRequest, db: DbSession) -> dict:
    """用数据集自带特征训练模型，产物作为跨仓库模型登记（不自动生效）。"""
    return success(start_dataset_training(db, payload.model_dump()))


@router.delete("/models/{model_run_id}", summary="删除模型记录")
def remove_model(model_run_id: Annotated[int, Path(ge=1)], db: DbSession) -> dict:
    """删除模型记录与产物；删除生效模型时自动选择同作用域 AUC 次优模型接替。"""
    delete_model(db, model_run_id)
    return success({"deleted": model_run_id})


__all__ = ["router"]
