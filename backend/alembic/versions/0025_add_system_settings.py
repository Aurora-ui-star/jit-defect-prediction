"""新增系统级设置表。

Revision ID: 0025_add_system_settings
Revises: 0023_drop_cleaning_normalization
Create Date: 2026-11-19

新增 system_setting，解决全局缺陷阈值没有仓库时丢失、新建仓库回落到 0.5 的问题。
归一化只在训练阶段执行（fit 训练集并写入 model_run.config），不再作为清洗步骤。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_add_system_settings"
down_revision: str | None = "0023_drop_cleaning_normalization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_setting",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("system_setting")
