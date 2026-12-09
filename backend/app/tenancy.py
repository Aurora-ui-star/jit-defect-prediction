"""租户作用域：把「当前账号能看到哪些数据」收在一个地方。

设计见 `openspec/changes/add-tenant-isolation`。核心原则：

- 接口层只负责把登录态换成 `Principal`，不自己拼 `where owner_id = ...`；
- 越权一律按「不存在」处理（404），不泄露资源是否存在；
- `JIT_TENANCY_ENABLED=false` 时退化为旧的全量可见行为，用于回退。

内部链路（worker、后台线程）没有登录态，可以传 `principal=None`；
这时不做归属过滤，但仍要显式调用 `owned_*`，让「这里放宽了校验」在代码里可见。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.models.dataset import Dataset
from app.models.model_run import ModelRun
from app.models.repository import Repository


@dataclass(frozen=True)
class Principal:
    """当前请求的身份。`is_admin` 预留给管理端，本期不使用。"""

    user_id: int
    is_admin: bool = False


def tenancy_enabled() -> bool:
    """是否启用租户隔离；关闭时退回旧行为。"""
    return bool(get_settings().tenancy_enabled)


def scope_owner(principal: Principal | None) -> int | None:
    """把身份换成过滤用的 owner_id；关闭隔离或无身份时返回 None（不过滤）。"""
    if principal is None or not tenancy_enabled():
        return None
    return principal.user_id


def owned_repository(
    session: Session, principal: Principal | None, repository_id: int
) -> Repository:
    """取当前账号的仓库；不存在或不属于本人一律 404。

    `owner_id` 为空的行是迁移前的存量数据（生产环境由 0028 回填，测试夹具可能留空），
    这里按「公共资源」放行，等存量数据清理完可以收紧。
    """
    repository = session.get(Repository, repository_id)
    owner = scope_owner(principal)
    if repository is None or (owner is not None and repository.owner_id not in (None, owner)):
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")
    return repository


def visible_dataset(session: Session, principal: Principal | None, dataset_id: int) -> Dataset:
    """取数据集：本人的，或内置（owner_id 为空）的公共数据集。"""
    dataset = session.get(Dataset, dataset_id)
    owner = scope_owner(principal)
    if dataset is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    if owner is not None and dataset.owner_id not in (None, owner):
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    return dataset


def is_builtin_dataset(dataset: Dataset) -> bool:
    """内置数据集：没有归属，且 key 由系统注册（不是用户上传的 upload-*）。"""
    if dataset.owner_id is not None:
        return False
    from app.offline.datasets import supported_keys

    return dataset.dataset_key in supported_keys()


def owned_dataset(session: Session, principal: Principal | None, dataset_id: int) -> Dataset:
    """取「只能由本人修改」的数据集：内置数据集在这里视为不可删改。"""
    dataset = visible_dataset(session, principal, dataset_id)
    owner = scope_owner(principal)
    if owner is not None and dataset.owner_id is None and is_builtin_dataset(dataset):
        raise ApiError(ErrorCode.FORBIDDEN, "内置数据集不可修改")
    return dataset


def owned_model(session: Session, principal: Principal | None, model_run_id: int) -> ModelRun:
    """取当前账号的模型记录；不存在或不属于本人一律 404。"""
    model = session.get(ModelRun, model_run_id)
    owner = scope_owner(principal)
    if model is None or (owner is not None and model.owner_id not in (None, owner)):
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)
    return model


def default_owner_id(principal: Principal | None) -> int | None:
    """写入时使用的归属：没有身份（worker）时返回 None。"""
    return None if principal is None else principal.user_id


__all__ = [
    "Principal",
    "default_owner_id",
    "is_builtin_dataset",
    "owned_dataset",
    "owned_model",
    "owned_repository",
    "scope_owner",
    "tenancy_enabled",
    "visible_dataset",
]
