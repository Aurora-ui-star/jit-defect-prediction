"""dataset 增加导入质量明细，dataset_sample 增加缺陷类型。

Revision ID: 0022_dataset_quality_details
Revises: 0021_repository_sequence_no
Create Date: 2026-11-16

公开数据集导入原先只登记元信息，页面拿不到原始行数与被跳过的行数；
本迁移把质量明细落到 dataset 表，并给样本补 defect_type，
让「加载公开数据集」可以展示真实数据、标签分布与缺陷类型分布。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_dataset_quality_details"
down_revision: str | None = "0021_repository_sequence_no"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column in (
        sa.Column("rows_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_invalid", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_duplicate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("positives", sa.Integer(), nullable=False, server_default="0"),
    ):
        op.add_column("dataset", column)
    op.add_column(
        "dataset_sample",
        sa.Column("defect_type", sa.String(length=60), nullable=True),
    )
    op.add_column(
        "dataset_sample",
        sa.Column("source_project", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "dataset_sample",
        sa.Column("committed_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "dataset_sample",
        sa.Column("features", sa.JSON(), nullable=True),
    )
    op.create_index(
        "ix_dataset_sample_commit_hash",
        "dataset_sample",
        ["commit_hash"],
    )


def downgrade() -> None:
    op.drop_index("ix_dataset_sample_commit_hash", table_name="dataset_sample")
    op.drop_column("dataset_sample", "features")
    op.drop_column("dataset_sample", "committed_at")
    op.drop_column("dataset_sample", "source_project")
    op.drop_column("dataset_sample", "defect_type")
    with op.batch_alter_table("dataset") as batch:
        batch.drop_column("positives")
        batch.drop_column("rows_duplicate")
        batch.drop_column("rows_invalid")
        batch.drop_column("rows_total")
