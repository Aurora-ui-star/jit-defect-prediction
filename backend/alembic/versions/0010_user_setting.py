"""新增 user_setting 表（B2 用户设置持久化）。

Revision ID: 0010_user_setting
Revises: 0009_user
Create Date: 2026-11-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_user_setting"
down_revision: str | None = "0009_user"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def upgrade() -> None:
    op.create_table(
        "user_setting",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            BIGINT,
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column("value", sa.String(2000), nullable=False),
        sa.UniqueConstraint("user_id", "key", name="uq_user_setting_user_key"),
    )


def downgrade() -> None:
    op.drop_table("user_setting")
