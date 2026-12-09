"""模型增加评估时间，把「训练」与「评估」分开。

需求：训练页只负责训练，不再自动算一堆指标；指标要用户到评估页点「开始评估」
才算，结果落在 `model_run` 的指标列上。

`evaluated_at` 为空即「尚未评估」。老数据按 `trained_at` 回填：它们训练时已经
算过指标，界面上不该突然变成「未评估」等着用户逐个点一遍。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0027_model_run_evaluated_at"
down_revision = "0026_repository_feature_sets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("model_run", sa.Column("evaluated_at", sa.DateTime(), nullable=True))
    # 已有记录都算评估过：它们训练时按 0.5 口径写过 f1 / precision / mcc
    op.execute("UPDATE model_run SET evaluated_at = trained_at WHERE evaluated_at IS NULL")


def downgrade() -> None:
    with op.batch_alter_table("model_run") as batch:
        batch.drop_column("evaluated_at")
