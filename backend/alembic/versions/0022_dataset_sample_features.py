"""上传数据集样本增加提交时间与特征列。

Kamei 这类原始 CSV 自带 14 维特征与提交时间，上传后可以直接训练；
只有标签的老格式仍然可用，两列新字段留空。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0022_dataset_sample_features"
down_revision = "0021_repository_sequence_no"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dataset_sample", sa.Column("committed_at", sa.DateTime(), nullable=True))
    op.add_column("dataset_sample", sa.Column("features", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("dataset_sample") as batch:
        batch.drop_column("features")
        batch.drop_column("committed_at")
