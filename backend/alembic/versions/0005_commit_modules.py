"""commit 增加 modules 列，承载「提交 → 模块」映射（任务 7.10）。

Revision ID: 0005_commit_modules
Revises: 0004_model_run_metrics
Create Date: 2026-10-28

按模块的风险分布需要知道每次提交触及哪些顶层目录。解析阶段把模块列表写入
`commit.modules`（JSON 数组），在线聚合直接按存储值分组。旧数据为 NULL，
重新分析仓库后回填。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_commit_modules"
down_revision: str | None = "0004_model_run_metrics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("commit", sa.Column("modules", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("commit", "modules")
