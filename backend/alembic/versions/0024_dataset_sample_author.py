"""上传样本增加作者列。

公开数据集的原始 CSV 常带 author / committer 列；样本预览页需要展示作者，
与仓库样本保持一致的列结构。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0024_dataset_sample_author"
down_revision = "0023_drop_cleaning_normalization"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dataset_sample", sa.Column("author", sa.String(length=80), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("dataset_sample") as batch:
        batch.drop_column("author")
