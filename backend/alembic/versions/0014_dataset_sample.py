"""新增 dataset_sample 表（B5 CSV 上传）。

Revision ID: 0014_dataset_sample
Revises: 0013_cleaning
Create Date: 2026-11-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_dataset_sample"
down_revision: str | None = "0013_cleaning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def upgrade() -> None:
    op.create_table(
        "dataset_sample",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "dataset_id",
            BIGINT,
            sa.ForeignKey("dataset.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_hash", sa.String(40), nullable=False),
        sa.Column("is_defect_introducing", sa.Boolean(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_dataset_sample_dataset_id", "dataset_sample", ["dataset_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_dataset_sample_dataset_id", table_name="dataset_sample")
    op.drop_table("dataset_sample")
