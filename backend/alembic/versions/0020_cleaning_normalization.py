"""清洗记录增加归一化统计列（预处理四步全部落地）。

Revision ID: 0020_cleaning_normalization
Revises: 0019_defect_threshold
Create Date: 2026-11-12

`normalize` 成为可勾选的清洗步骤后，`cleaning_run` 需要保存这一步的拟合区间与
归一化前后的逐维统计。该列可空：勾选其他步骤（或历史记录）时为 NULL。

统计是**诊断口径**（按当前未排除样本拟合，只用于页面展示）；训练时的归一化区间
由训练集单独拟合并随模型保存到 `model_run.config["normalization"]`，两者互不复用。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_cleaning_normalization"
down_revision: str | None = "0019_defect_threshold"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cleaning_run", sa.Column("normalization", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("cleaning_run") as batch:
        batch.drop_column("normalization")
