"""repository 增加用户可见的独立序号。

Revision ID: 0021_repository_sequence_no
Revises: 0020_cleaning_normalization
Create Date: 2026-11-15

数据库主键可能因删除产生断层（如 1、5、6、7、8），不适合直接展示给用户。
本迁移按现有创建顺序回填连续序号，后续新仓库由 RepositoryRepo 递增分配。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_repository_sequence_no"
down_revision: str | None = "0020_cleaning_normalization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "repository",
        sa.Column("sequence_no", sa.Integer(), nullable=True),
    )
    connection = op.get_bind()
    ids = [
        row[0]
        for row in connection.execute(sa.text("SELECT id FROM repository ORDER BY id")).fetchall()
    ]
    for sequence_no, repository_id in enumerate(ids, start=1):
        connection.execute(
            sa.text("UPDATE repository SET sequence_no = :sequence_no WHERE id = :repository_id"),
            {"sequence_no": sequence_no, "repository_id": repository_id},
        )
    op.create_index(
        "ix_repository_sequence_no",
        "repository",
        ["sequence_no"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_repository_sequence_no", table_name="repository")
    with op.batch_alter_table("repository") as batch:
        batch.drop_column("sequence_no")
