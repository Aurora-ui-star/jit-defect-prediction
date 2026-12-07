"""model_run 软删除：删除改为打时间戳，列表与模型选择立即隐藏。"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0032_model_soft_delete"
down_revision = "0031_audit_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("model_run") as batch:
        batch.add_column(sa.Column("deleted_at", sa.DateTime(), nullable=True))
        batch.create_index("ix_model_run_deleted_at", ["deleted_at"])


def downgrade() -> None:
    with op.batch_alter_table("model_run") as batch:
        batch.drop_index("ix_model_run_deleted_at")
        batch.drop_column("deleted_at")
