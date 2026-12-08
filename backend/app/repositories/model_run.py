"""model_run 表的数据访问。含「当前生效模型」的唯一性维护。"""

from __future__ import annotations

from sqlalchemy import select, update

from app.models.model_run import ModelRun
from app.repositories.base import BaseRepo


class ModelRunRepo(BaseRepo[ModelRun]):
    """模型训练记录仓储。

    生效标记按「作用域」互斥：每个仓库至多一个生效的仓库模型，全局至多一个
    生效的全局模型。两者互不影响——否则训练/激活一个全局模型会把所有仓库的
    生效标记清掉，看板与风险列表就会各说各话。
    """

    model = ModelRun

    def get_active(self) -> ModelRun | None:
        """返回当前生效的**全局**模型；全局至多一个，没有则为 None。"""
        return self.session.scalar(
            select(ModelRun)
            .where(ModelRun.repository_id.is_(None))
            .where(ModelRun.deleted_at.is_(None))
            .where(ModelRun.is_active.is_(True))
        )

    def get_active_for_repository(self, repository_id: int | None) -> ModelRun | None:
        """返回指定作用域下生效的模型；`repository_id=None` 表示全局作用域。"""
        if repository_id is None:
            return self.get_active()
        return self.session.scalar(
            select(ModelRun)
            .where(ModelRun.repository_id == repository_id)
            .where(ModelRun.deleted_at.is_(None))
            .where(ModelRun.is_active.is_(True))
        )

    def list_by_auc(self, *, descending: bool = True) -> list[ModelRun]:
        """按 AUC 排序返回全部模型记录，供对比查询使用。

        AUC 相同的记录再按 id 升序兜底，保证同一批数据每次返回的顺序一致
        （否则前端对比表在刷新后可能整行换位）。
        """
        order = ModelRun.auc.desc() if descending else ModelRun.auc.asc()
        stmt = (
            select(ModelRun).where(ModelRun.deleted_at.is_(None)).order_by(order, ModelRun.id.asc())
        )
        return list(self.session.scalars(stmt))

    def activate(self, model: ModelRun) -> ModelRun:
        """把指定模型置为生效，并清掉**同一作用域**里其他模型的生效标记。

        只清同作用域：激活仓库 A 的模型不该让仓库 B 或全局模型失效。
        """
        stmt = update(ModelRun).values(is_active=False)
        if model.repository_id is None:
            stmt = stmt.where(ModelRun.repository_id.is_(None))
        else:
            stmt = stmt.where(ModelRun.repository_id == model.repository_id)
        self.session.execute(stmt)
        model.is_active = True
        self.session.flush()
        return model
