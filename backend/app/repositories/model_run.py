"""model_run 表的数据访问。含「当前生效模型」的唯一性维护。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.model_run import ModelRun
from app.repositories.base import BaseRepo


class ModelRunRepo(BaseRepo[ModelRun]):
    """模型训练记录仓储。

    生效标记按「作用域」互斥：每个仓库至多一个生效的仓库模型；全局作用域按
    所有者各至多一个生效模型。两者互不影响——否则训练/激活一个全局模型会把
    所有仓库的生效标记清掉，看板与风险列表就会各说各话。
    """

    model = ModelRun

    def get_active(self) -> ModelRun | None:
        """返回当前生效的**全局**模型；全局至多一个，没有则为 None。

        数据集模型（作用域 dataset）也以 ``repository_id = NULL`` 存储，不能只按
        字段过滤，否则会被误当成全局兜底模型。
        """
        from app.services.model_scope import SCOPE_GLOBAL, scope_of

        rows = self.session.scalars(
            select(ModelRun)
            .where(ModelRun.repository_id.is_(None))
            .where(ModelRun.deleted_at.is_(None))
            .where(ModelRun.is_active.is_(True))
            .order_by(ModelRun.id.asc())
        )
        return next((model for model in rows if scope_of(model) == SCOPE_GLOBAL), None)

    def get_active_for_repository(
        self, repository_id: int | None, *, owner_id: int | None = None
    ) -> ModelRun | None:
        """返回指定作用域下生效的模型；`repository_id=None` 表示全局作用域。

        全局模型按所有者隔离，传入 `owner_id` 时只看该账号自己的全局生效模型
        （含历史无主模型由调用方自行决定是否回退）。
        """
        if repository_id is None:
            if owner_id is None:
                return self.get_active()
            from app.services.model_scope import SCOPE_GLOBAL, scope_of

            rows = self.session.scalars(
                select(ModelRun)
                .where(ModelRun.repository_id.is_(None))
                .where(ModelRun.deleted_at.is_(None))
                .where(ModelRun.is_active.is_(True))
                .order_by(ModelRun.id.asc())
            )
            legacy = None
            for model in rows:
                if scope_of(model) != SCOPE_GLOBAL:
                    continue
                if model.owner_id == owner_id:
                    return model
                if model.owner_id is None and legacy is None:
                    legacy = model
            return legacy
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

        只清同作用域：激活仓库 A 的模型不该让仓库 B 或全局模型失效；
        全局模型与数据集模型同以 ``repository_id = NULL`` 存储，因此还要按
        ``scope_of`` / ``dataset_key_of`` 收窄；全局模型再按所有者隔离，
        避免一个账号的全局模型把另一个账号的生效标记清掉。
        """
        from app.services.model_scope import SCOPE_DATASET, dataset_key_of, scope_of

        scope = scope_of(model)
        dataset_key = dataset_key_of(model)
        stmt = select(ModelRun).where(ModelRun.is_active.is_(True))
        if model.repository_id is None:
            stmt = stmt.where(ModelRun.repository_id.is_(None))
            if scope == SCOPE_DATASET:
                stmt = stmt.where(ModelRun.owner_id == model.owner_id)
        else:
            stmt = stmt.where(ModelRun.repository_id == model.repository_id)
        for other in self.session.scalars(stmt):
            if other.id == model.id:
                continue
            if scope_of(other) != scope:
                continue
            if scope == SCOPE_DATASET and dataset_key_of(other) != dataset_key:
                continue
            if model.repository_id is None and other.owner_id != model.owner_id:
                continue
            other.is_active = False
        model.is_active = True
        self.session.flush()
        return model
