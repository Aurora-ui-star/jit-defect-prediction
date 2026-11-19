"""dataset 增加导入质量明细，dataset_sample 增加缺陷类型与来源项目。

Revision ID: 0024_dataset_quality_details
Revises: 0023_drop_cleaning_normalization
Create Date: 2026-11-19

公开数据集导入原先只登记元信息，页面拿不到原始行数与被跳过的行数；
本迁移把质量明细落到 dataset 表，并给样本补 defect_type / source_project，
让「加载公开数据集」可以展示真实数据、标签分布与项目分布。

committed_at 与 features 已由 0022_dataset_sample_features 添加，本迁移不重复。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_dataset_quality_details"
down_revision: str | None = "0023_drop_cleaning_normalization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    dataset_columns = {column["name"] for column in inspector.get_columns("dataset")}
    for name, column in (
        ("rows_total", sa.Column("rows_total", sa.Integer(), nullable=False, server_default="0")),
        (
            "rows_invalid",
            sa.Column("rows_invalid", sa.Integer(), nullable=False, server_default="0"),
        ),
        (
            "rows_duplicate",
            sa.Column("rows_duplicate", sa.Integer(), nullable=False, server_default="0"),
        ),
        ("positives", sa.Column("positives", sa.Integer(), nullable=False, server_default="0")),
    ):
        if name not in dataset_columns:
            op.add_column("dataset", column)
    sample_columns = {column["name"] for column in inspector.get_columns("dataset_sample")}
    if "defect_type" not in sample_columns:
        op.add_column(
            "dataset_sample",
            sa.Column("defect_type", sa.String(length=60), nullable=True),
        )
    if "source_project" not in sample_columns:
        op.add_column(
            "dataset_sample",
            sa.Column("source_project", sa.String(length=40), nullable=True),
        )
    # MySQL 不支持 CREATE INDEX IF NOT EXISTS；先查再建，兼容已经手工执行过
    # 旧版 0022 迁移的本地库。
    existing = {index["name"] for index in inspector.get_indexes("dataset_sample")}
    if "ix_dataset_sample_commit_hash" not in existing:
        op.create_index(
            "ix_dataset_sample_commit_hash",
            "dataset_sample",
            ["commit_hash"],
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {index["name"] for index in inspector.get_indexes("dataset_sample")}
    if "ix_dataset_sample_commit_hash" in existing:
        op.drop_index("ix_dataset_sample_commit_hash", table_name="dataset_sample")
    op.drop_column("dataset_sample", "source_project")
    op.drop_column("dataset_sample", "defect_type")
    with op.batch_alter_table("dataset") as batch:
        batch.drop_column("positives")
        batch.drop_column("rows_duplicate")
        batch.drop_column("rows_invalid")
        batch.drop_column("rows_total")
