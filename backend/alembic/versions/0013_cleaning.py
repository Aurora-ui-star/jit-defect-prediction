"""新增 cleaning_run 表与 feature_vector 清洗标记（A4）。

Revision ID: 0013_cleaning
Revises: 0012_commit_file_diffs
Create Date: 2026-11-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_cleaning"
down_revision: str | None = "0012_commit_file_diffs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def upgrade() -> None:
    op.create_table(
        "cleaning_run",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "repository_id",
            BIGINT,
            sa.ForeignKey("repository.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("before", sa.JSON(), nullable=False),
        sa.Column("after", sa.JSON(), nullable=False),
        sa.Column(
            "executed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
    )
    op.add_column(
        "feature_vector",
        sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default="0"),
    )
    op.add_column(
        "feature_vector",
        sa.Column("is_excluded", sa.Boolean(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("feature_vector", "is_excluded")
    op.drop_column("feature_vector", "is_duplicate")
    op.drop_table("cleaning_run")
