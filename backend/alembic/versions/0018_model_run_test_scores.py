"""model_run 增加测试集打分快照（C8）。

Revision ID: 0018_model_run_test_scores
Revises: 0017_prediction_attributions
Create Date: 2026-11-09

存 ``{"labels": [...], "scores": [...]}``，让评估页能按仓库当前风险阈值
重算 F1 / Precision / Recall。历史记录为 NULL，读取时回落 ``f1`` / ``precision`` 存值。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_model_run_test_scores"
down_revision: str | None = "0017_prediction_attributions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_run", sa.Column("test_scores", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("model_run", "test_scores")
