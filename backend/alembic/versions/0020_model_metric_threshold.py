"""模型记录补充 Recall 与评估阈值（C8 指标随阈值重算）。

Revision ID: 0020_model_metric_threshold
Revises: 0019_cleaning_normalization
Create Date: 2026-11-12

阈值从「三档」改为「单值二分类」后，F1 / Precision / Recall / MCC 都随判定线变化。
本迁移给 ``model_run`` 补两列：

- ``recall``：此前只在内部算过、没有落库，现在与其它三项指标一起展示；
- ``threshold``：这组指标对应的判定阈值（历史模型为 NULL，表示当时用的是默认 0.5）。

存量模型不在这里重算——重算需要测试集预测快照或预测记录，属于业务逻辑，由
``PUT /repositories/{id}/threshold`` 触发时统一处理。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_model_metric_threshold"
down_revision: str | None = "0019_cleaning_normalization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_run", sa.Column("recall", sa.Float(), nullable=True))
    op.add_column("model_run", sa.Column("threshold", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("model_run") as batch:
        batch.drop_column("threshold")
        batch.drop_column("recall")
