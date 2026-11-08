"""训练批次与逐轮指标（A1）。

Revision ID: 0015_training_batches
Revises: 0014_dataset_sample
Create Date: 2026-11-08

- model_run 增加 batch_id / config / status / error 四列，支持「一次训练一批模型」；
- 新增 training_epoch 表，记录深度模型逐轮 loss 与验证 AUC。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_training_batches"
down_revision: str | None = "0014_dataset_sample"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def upgrade() -> None:
    op.add_column("model_run", sa.Column("batch_id", sa.String(36), nullable=True))
    op.create_index("ix_model_run_batch_id", "model_run", ["batch_id"])
    op.add_column("model_run", sa.Column("config", sa.JSON(), nullable=True))
    op.add_column(
        "model_run",
        sa.Column("status", sa.String(20), nullable=False, server_default="DONE"),
    )
    op.add_column("model_run", sa.Column("error", sa.Text(), nullable=True))

    op.create_table(
        "training_epoch",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "model_run_id",
            BIGINT,
            sa.ForeignKey("model_run.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("epoch", sa.Integer(), nullable=False),
        sa.Column("loss", sa.Float(), nullable=True),
        sa.Column("val_auc", sa.Float(), nullable=True),
        sa.UniqueConstraint("model_run_id", "epoch", name="uq_training_epoch_run_epoch"),
    )
    op.create_index("ix_training_epoch_model_run_id", "training_epoch", ["model_run_id"])


def downgrade() -> None:
    op.drop_index("ix_training_epoch_model_run_id", table_name="training_epoch")
    op.drop_table("training_epoch")
    op.drop_column("model_run", "error")
    op.drop_column("model_run", "status")
    op.drop_column("model_run", "config")
    op.drop_index("ix_model_run_batch_id", table_name="model_run")
    op.drop_column("model_run", "batch_id")
