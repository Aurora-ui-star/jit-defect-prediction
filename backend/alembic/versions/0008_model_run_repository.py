"""为 model_run 增加 repository_id：模型按仓库归属。

每个仓库独立建模（参考 CodeScene）：风险列表与生效模型都按仓库解析。
NULL 表示跨仓库的全局模型，为将来切换预留。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0008_model_run_repository"
down_revision: str | None = "0007_repository_progress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 用 batch 模式：SQLite 不支持直接 ALTER 约束，测试库用的是 SQLite
    with op.batch_alter_table("model_run") as batch:
        batch.add_column(sa.Column("repository_id", sa.BigInteger(), nullable=True))
        batch.create_index("ix_model_run_repository_id", ["repository_id"])
        batch.create_foreign_key(
            "fk_model_run_repository",
            "repository",
            ["repository_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("model_run") as batch:
        batch.drop_constraint("fk_model_run_repository", type_="foreignkey")
        batch.drop_index("ix_model_run_repository_id")
        batch.drop_column("repository_id")
