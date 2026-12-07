"""worker 租约：仓库表增加 worker_id / lease_until / attempts。

多 worker 部署时，靠这三个字段保证同一任务只被一个进程执行：
`_claim` 用条件 UPDATE 原子地把 QUEUED 改成 RUNNING 并写入租约，
心跳定期续租，崩溃后租约过期才允许别人接手。

Revision ID: 0029_worker_lease
Revises: 0028_tenant_owner
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029_worker_lease"
down_revision: str | None = "0028_tenant_owner"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("repository") as batch:
        batch.add_column(sa.Column("worker_id", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("lease_until", sa.DateTime(), nullable=True))
        batch.add_column(
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0")
        )
        batch.create_index("ix_repository_worker_id", ["worker_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("repository") as batch:
        batch.drop_index("ix_repository_worker_id")
        batch.drop_column("attempts")
        batch.drop_column("lease_until")
        batch.drop_column("worker_id")
