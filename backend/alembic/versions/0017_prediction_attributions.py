"""prediction 增加按方法缓存的归因结果（C3）。

Revision ID: 0017_prediction_attributions
Revises: 0016_repository_thresholds
Create Date: 2026-11-09

新增 ``attributions``（JSON，可空）：结构为 ``{"shap": [...], "lime": [...]}``，
使 SHAP 与 LIME 两种归因结果互不覆盖。既有记录该列为空，读取时按
``top_factors`` 兜底，不受影响。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_prediction_attributions"
down_revision: str | None = "0016_repository_thresholds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("prediction", sa.Column("attributions", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("prediction", "attributions")
