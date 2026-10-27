"""model_run 表的数据访问。含「当前生效模型」的唯一性维护。"""

from __future__ import annotations

from sqlalchemy import select, update

from app.models.model_run import ModelRun
from app.repositories.base import BaseRepo


class ModelRunRepo(BaseRepo[ModelRun]):
    """模型训练记录仓储。"""

    model = ModelRun

    def get_active(self) -> ModelRun | None:
        """返回当前生效模型；系统中至多一个。"""
        return self.session.scalar(select(ModelRun).where(ModelRun.is_active.is_(True)))

    def list_by_auc(self, *, descending: bool = True) -> list[ModelRun]:
        """按 AUC 排序返回全部模型记录，供对比查询使用。

        AUC 相同的记录再按 id 升序兜底，保证同一批数据每次返回的顺序一致
        （否则前端对比表在刷新后可能整行换位）。
        """
        order = ModelRun.auc.desc() if descending else ModelRun.auc.asc()
        stmt = select(ModelRun).order_by(order, ModelRun.id.asc())
        return list(self.session.scalars(stmt))

    def activate(self, model: ModelRun) -> ModelRun:
        """把指定模型置为生效，其余模型置为非生效。"""
        self.session.execute(update(ModelRun).values(is_active=False))
        model.is_active = True
        self.session.flush()
        return model
