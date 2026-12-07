"""租户隔离第一步：给仓库、数据集、模型加上归属账号。

需求见 `openspec/changes/add-tenant-isolation`。本迁移只做「加列 + 回填 + 换唯一键」，
不改接口行为；接口层的归属校验在同一 PR 内一起上线。

为什么列可空：worker 等没有登录上下文的内部链路要能继续写；真正的「必须有归属」
由接口层与仓储层的作用域函数保证。等内部链路也带上归属后，可再起一个迁移收紧。

唯一键从全局改为租户内：
- `repository(owner_id, url)`：允许两个账号接入同一个 GitHub 地址
- `dataset(owner_id, dataset_key)`：允许同名数据集共存；`owner_id` 为空的是内置数据集
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0028_tenant_owner"
down_revision = "0027_model_run_evaluated_at"
branch_labels = None
depends_on = None


def _first_user_id(bind: sa.engine.Connection) -> int | None:
    """取最早注册的账号作为存量数据的归属；没有账号时返回 None。"""
    return bind.execute(sa.text("SELECT MIN(id) FROM user")).scalar()


def _has_rows(bind: sa.engine.Connection, table: str) -> bool:
    return bool(bind.execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first())


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("repository") as batch:
        batch.add_column(sa.Column("owner_id", sa.BigInteger(), nullable=True))
        batch.create_index("ix_repository_owner_id", ["owner_id"])
        batch.drop_constraint("uq_repository_url", type_="unique")

    with op.batch_alter_table("dataset") as batch:
        batch.add_column(sa.Column("owner_id", sa.BigInteger(), nullable=True))
        batch.create_index("ix_dataset_owner_id", ["owner_id"])
        batch.drop_constraint("uq_dataset_key", type_="unique")

    with op.batch_alter_table("model_run") as batch:
        batch.add_column(sa.Column("owner_id", sa.BigInteger(), nullable=True))
        batch.create_index("ix_model_run_owner_id", ["owner_id"])

    # 回填：把存量数据归给最早注册的账号。没有任何账号时只在库是空的情况下放行，
    # 否则中止迁移——宁可失败，也不要留下一批「没有归属」的数据。
    owner_id = _first_user_id(bind)
    if owner_id is None:
        if (
            _has_rows(bind, "repository")
            or _has_rows(bind, "dataset")
            or _has_rows(bind, "model_run")
        ):
            raise RuntimeError(
                "tenant migration aborted: 存在业务数据但没有任何账号，无法回填 owner_id"
            )
    else:
        for table in ("repository", "model_run"):
            bind.execute(
                sa.text(f"UPDATE {table} SET owner_id = :owner_id WHERE owner_id IS NULL"),
                {"owner_id": owner_id},
            )
        # 数据集只回填「上传的」那些：内置数据集的 dataset_key 与注册表一致，
        # 它们在迁移前就已入库，这里统一留空表示公共只读资源。
        bind.execute(
            sa.text(
                "UPDATE dataset SET owner_id = :owner_id "
                "WHERE owner_id IS NULL AND dataset_key LIKE 'upload-%'"
            ),
            {"owner_id": owner_id},
        )

    with op.batch_alter_table("repository") as batch:
        batch.create_unique_constraint("uq_repository_owner_url", ["owner_id", "url"])

    with op.batch_alter_table("dataset") as batch:
        batch.create_unique_constraint("uq_dataset_owner_key", ["owner_id", "dataset_key"])


def downgrade() -> None:
    with op.batch_alter_table("dataset") as batch:
        batch.drop_constraint("uq_dataset_owner_key", type_="unique")
        batch.drop_index("ix_dataset_owner_id")
        batch.drop_column("owner_id")

    with op.batch_alter_table("repository") as batch:
        batch.drop_constraint("uq_repository_owner_url", type_="unique")
        batch.drop_index("ix_repository_owner_id")
        batch.drop_column("owner_id")
        batch.create_unique_constraint("uq_repository_url", ["url"])

    with op.batch_alter_table("dataset") as batch:
        batch.create_unique_constraint("uq_dataset_key", ["dataset_key"])

    with op.batch_alter_table("model_run") as batch:
        batch.drop_index("ix_model_run_owner_id")
        batch.drop_column("owner_id")
