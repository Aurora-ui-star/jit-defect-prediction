"""feature_vector 的 14 维特征允许为空，供「缺失特征」清洗步骤使用。

真实分析管线总是算出 14 维；这里放开 NOT NULL 是为了让历史/外部导入的脏样本
能被表达出来，清洗步骤 `drop_missing` 才能实际生效。预测/训练遇到空特征会跳过。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0025_feature_vector_nullable"
down_revision = "0024_dataset_sample_author"
branch_labels = None
depends_on = None

_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("f1_ns", sa.Integer()),
    ("f2_nd", sa.Integer()),
    ("f3_nf", sa.Integer()),
    ("f4_entropy", sa.Float()),
    ("f5_la", sa.Integer()),
    ("f6_ld", sa.Integer()),
    ("f7_lt", sa.Integer()),
    ("f8_fix", sa.Boolean()),
    ("f9_ndev", sa.Integer()),
    ("f10_age", sa.Float()),
    ("f11_sexp", sa.Float()),
    ("f12_rexp", sa.Float()),
    ("f13_exp", sa.Float()),
    ("f14_nuc", sa.Integer()),
)


def upgrade() -> None:
    with op.batch_alter_table("feature_vector") as batch:
        for column, existing in _COLUMNS:
            batch.alter_column(column, existing_type=existing, nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("feature_vector") as batch:
        for column, existing in _COLUMNS:
            batch.alter_column(column, existing_type=existing, nullable=False)
