"""F14 由 SCTR 更名为 NUC（修改文件的唯一变更次数）

Revision ID: 0003_rename_f14_nuc
Revises: 0002_dataset_and_semantic
Create Date: 2026-10-14

对应《产品设计文档》v0.3 的特征定义修订：原「SCTR 子系统变更次数」
改为「NUC 修改文件的唯一变更次数」。按项目约定以新增迁移的方式改名，
不修改已应用的 0001，避免与既有数据库的 alembic_version 脱节。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_rename_f14_nuc"
down_revision: str | None = "0002_dataset_and_semantic"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("feature_vector") as batch:
        batch.alter_column("f14_sctr", new_column_name="f14_nuc", existing_type=sa.Integer())


def downgrade() -> None:
    with op.batch_alter_table("feature_vector") as batch:
        batch.alter_column("f14_nuc", new_column_name="f14_sctr", existing_type=sa.Integer())
