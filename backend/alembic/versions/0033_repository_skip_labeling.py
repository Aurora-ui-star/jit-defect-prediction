"""repository 增加跳过 SZZ 标注开关。"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0033_repository_skip_labeling"
down_revision = "0032_model_soft_delete"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("repository") as batch:
        batch.add_column(
            sa.Column(
                "skip_labeling",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("repository") as batch:
        batch.drop_column("skip_labeling")
