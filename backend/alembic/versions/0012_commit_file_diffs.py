"""commit 增加 file_diffs 列（B6 源码展示）。

Revision ID: 0012_commit_file_diffs
Revises: 0011_commit_szz_trace
Create Date: 2026-11-05

存储每次提交的按文件 diff 行（含行号、类型、内容、是否在变更内），供详情页展示源码。
旧数据为 NULL，重新分析后回填。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_commit_file_diffs"
down_revision: str | None = "0011_commit_szz_trace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("commit", sa.Column("file_diffs", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("commit", "file_diffs")
