"""commit 增加 szz_fix_commits 列（B4 SZZ 标注溯源）。

Revision ID: 0011_commit_szz_trace
Revises: 0010_user_setting
Create Date: 2026-11-05

存储「引入提交 → 回溯到它的修复提交」链路；旧数据为 NULL，重新分析后回填。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_commit_szz_trace"
down_revision: str | None = "0010_user_setting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("commit", sa.Column("szz_fix_commits", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("commit", "szz_fix_commits")
