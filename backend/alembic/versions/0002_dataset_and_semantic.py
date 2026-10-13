"""新增 dataset 表，并为 commit / feature_vector 增列

Revision ID: 0002_dataset_and_semantic
Revises: 0001_initial_schema
Create Date: 2026-10-13

对应《产品设计文档》v0.2：数据库由 5 张表扩展为 6 张表
（新增 dataset；commit 增 defect_type；feature_vector 增 feature_set 与 semantic_vector）。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_dataset_and_semantic"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer, "sqlite")
NOW = sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    op.create_table(
        "dataset",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column("dataset_key", sa.String(80), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("source_url", sa.String(255), nullable=True),
        sa.Column("label_scheme", sa.String(40), nullable=True),
        sa.Column("sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quality_note", sa.Text(), nullable=True),
        sa.Column("imported_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.UniqueConstraint("dataset_key", name="uq_dataset_key"),
    )

    op.add_column("commit", sa.Column("defect_type", sa.String(40), nullable=True))

    op.add_column(
        "feature_vector",
        sa.Column(
            "feature_set",
            sa.String(20),
            nullable=False,
            server_default="kamei14",
        ),
    )
    op.add_column("feature_vector", sa.Column("semantic_vector", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("feature_vector", "semantic_vector")
    op.drop_column("feature_vector", "feature_set")
    op.drop_column("commit", "defect_type")
    op.drop_table("dataset")
