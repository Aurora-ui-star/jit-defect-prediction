"""通用仓储基类：持有会话并提供基于主键的增删改查。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Generic, TypeVar

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)
_INSTANCE_STATE_KEY = "_sa_instance_state"


class BaseRepo(Generic[ModelT]):
    """以主键为标识的通用仓储；子类只需声明 `model`。"""

    model: type[ModelT]

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, entity_id: int) -> ModelT | None:
        """按主键取单个实体。"""
        return self.session.get(self.model, entity_id)

    def list(self, *, offset: int = 0, limit: int = 100) -> list[ModelT]:
        """按主键升序分页返回实体。"""
        stmt = (
            select(self.model)
            .order_by(inspect(self.model).primary_key[0])
            .offset(offset)
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def count(self) -> int:
        """返回实体总数。"""
        stmt = select(func.count()).select_from(self.model)
        return int(self.session.scalar(stmt) or 0)

    def add(self, entity: ModelT) -> ModelT:
        """新增实体并立即 flush，使主键可用。"""
        self.session.add(entity)
        self.session.flush()
        return entity

    def delete(self, entity: ModelT) -> None:
        """删除实体。"""
        self.session.delete(entity)
        self.session.flush()

    def merge_fields(self, target: ModelT, source: ModelT, fields: Sequence[str]) -> None:
        """把 source 上「显式赋值过」的字段合并到 target。

        未赋值的字段保持 target 原值——否则会用 None 覆盖目标行的非空列。
        """
        assigned = set(inspect(source).dict) - {_INSTANCE_STATE_KEY}
        for field in fields:
            if field in assigned:
                setattr(target, field, getattr(source, field))
