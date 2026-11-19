"""移除清洗记录里的归一化统计（归一化只在训练阶段做）

Revision ID: 0023_drop_cleaning_normalization
Revises: 0022_dataset_sample_features
Create Date: 2026-11-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_drop_cleaning_normalization"
down_revision: str | None = "0022_dataset_sample_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("cleaning_run") as batch:
        batch.drop_column("normalization")


def downgrade() -> None:
    with op.batch_alter_table("cleaning_run") as batch:
        batch.add_column(sa.Column("normalization", sa.JSON(), nullable=True))
