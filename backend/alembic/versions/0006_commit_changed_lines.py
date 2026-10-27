"""commit 增加 changed_lines 列，承载新增行的行范围（API-09 行级定位）。

Revision ID: 0006_commit_changed_lines
Revises: 0005_commit_modules
Create Date: 2026-10-28

行级可疑度定位需要知道每次提交在**新文件侧**新增了哪些行。解析阶段把
`{path: [[起始行, 行数], ...]}` 写入 `commit.changed_lines`（JSON），在线定位接口
按需读取。旧数据为 NULL，重新分析仓库后回填。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_commit_changed_lines"
down_revision: str | None = "0005_commit_modules"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("commit", sa.Column("changed_lines", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("commit", "changed_lines")
