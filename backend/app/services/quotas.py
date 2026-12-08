"""每账号配额（P3）。

配额是「防一个人把库占满」的粗粒度上限，按数量算，不涉及字节：
仓库数、数据集数、模型数。默认值宽松（20 / 20 / 200），可在配置里调。
"""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.model_run import ModelRun
from app.models.repository import Repository


def _count_repositories(session: Session, owner_id: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(Repository)
            .where(or_(Repository.owner_id == owner_id, Repository.owner_id.is_(None)))
        )
        or 0
    )


def _count_datasets(session: Session, owner_id: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(Dataset)
            .where(or_(Dataset.owner_id == owner_id, Dataset.owner_id.is_(None)))
        )
        or 0
    )


def _count_models(session: Session, owner_id: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(ModelRun)
            .where(or_(ModelRun.owner_id == owner_id, ModelRun.owner_id.is_(None)))
        )
        or 0
    )


def _fail(message: str) -> None:
    raise ApiError(ErrorCode.QUOTA_EXCEEDED, message)


def ensure_repository_quota(session: Session, owner_id: int | None) -> None:
    """新建仓库前检查数量上限。"""
    if owner_id is None:
        return
    limit = get_settings().quota_max_repositories
    if _count_repositories(session, owner_id) >= limit:
        _fail(f"仓库数量已达上限（{limit} 个），请先删除不用的仓库")


def ensure_dataset_quota(session: Session, owner_id: int | None) -> None:
    """上传/导入数据集前检查数量上限。"""
    if owner_id is None:
        return
    limit = get_settings().quota_max_datasets
    if _count_datasets(session, owner_id) >= limit:
        _fail(f"数据集数量已达上限（{limit} 个），请先删除不用的数据集")


def ensure_model_quota(session: Session, owner_id: int | None) -> None:
    """发起训练前检查模型数量上限，避免模型表无限膨胀。"""
    if owner_id is None:
        return
    limit = get_settings().quota_max_models
    if _count_models(session, owner_id) >= limit:
        _fail(f"模型数量已达上限（{limit} 个），请先清理历史模型")
