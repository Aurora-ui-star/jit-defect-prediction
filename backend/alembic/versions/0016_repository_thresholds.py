"""repository 增加仓库级风险阈值（A3）。

Revision ID: 0016_repository_thresholds
Revises: 0015_training_batches
Create Date: 2026-11-08

两列为空时沿用全局设置 `JIT_RISK_THRESHOLD_HIGH/MEDIUM`。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_repository_thresholds"
down_revision: str | None = "0015_training_batches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("repository", sa.Column("threshold_high", sa.Float(), nullable=True))
    op.add_column("repository", sa.Column("threshold_medium", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("repository", "threshold_medium")
    op.drop_column("repository", "threshold_high")
