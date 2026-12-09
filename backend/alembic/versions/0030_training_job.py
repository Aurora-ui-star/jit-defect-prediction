"""训练任务队列：新增 training_job 表。

Revision ID: 0030_training_job
Revises: 0029_worker_lease
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_training_job"
down_revision: str | None = "0029_worker_lease"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "training_job",
        # SQLite 只有 INTEGER PRIMARY KEY 才自动递增，BIGINT 会报 NOT NULL
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        sa.Column("batch_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column(
            "owner_id",
            sa.BigInteger(),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "repository_id",
            sa.BigInteger(),
            sa.ForeignKey("repository.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "dataset_id",
            sa.BigInteger(),
            sa.ForeignKey("dataset.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("executor_id", sa.String(length=64), nullable=True),
        sa.Column("lease_until", sa.DateTime(), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_training_job_status_created", "training_job", ["status", "created_at"])
    op.create_index("ix_training_job_owner", "training_job", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_training_job_owner", table_name="training_job")
    op.drop_index("ix_training_job_status_created", table_name="training_job")
    op.drop_table("training_job")
