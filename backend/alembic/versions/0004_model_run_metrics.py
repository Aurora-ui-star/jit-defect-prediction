"""为 model_run 补充 effort-unaware 指标列与特征集标识

Revision ID: 0004_model_run_metrics
Revises: 0003_rename_f14_nuc
Create Date: 2026-10-15

对应 OpenSpec 变更 `add-model-suite`：
- 规格要求 effort-unaware 至少给出 AUC / F1 / **Precision** / **MCC** 四项，
  原表仅有 auc 与 f1，补 precision 与 mcc 两列；
- `add-incremental-and-comparison` 要求产出「模型 × 特征集」共 16 组评估结果，
  原表无法区分同一模型在两类特征集上的两次训练，补 feature_set 列。

feature_set 不加唯一约束：增量更新会在同一「模型 × 特征集」上反复产出新记录，
唯一性由 model_run.id 承担。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_model_run_metrics"
down_revision: str | None = "0003_rename_f14_nuc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEATURE_SET_DEFAULT = "kamei14"


def upgrade() -> None:
    op.add_column("model_run", sa.Column("precision", sa.Float(), nullable=True))
    op.add_column("model_run", sa.Column("mcc", sa.Float(), nullable=True))
    op.add_column(
        "model_run",
        sa.Column(
            "feature_set",
            sa.String(20),
            nullable=False,
            server_default=FEATURE_SET_DEFAULT,
        ),
    )


def downgrade() -> None:
    op.drop_column("model_run", "feature_set")
    op.drop_column("model_run", "mcc")
    op.drop_column("model_run", "precision")
