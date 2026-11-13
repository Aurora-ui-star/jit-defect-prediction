"""仓库级缺陷阈值合并为单值（二分类 0.5）。

Revision ID: 0018_defect_threshold
Revises: 0017_prediction_attributions
Create Date: 2026-11-12

背景：判定口径从「HIGH / MEDIUM / LOW 三档」改为「≥ 阈值即有缺陷」的二分类，
因此 ``repository`` 上的两个阈值列合并为单一 ``defect_threshold``：

1. 新增 ``defect_threshold``（可空，空表示沿用全局 ``JIT_DEFECT_THRESHOLD``）；
2. 用原 ``threshold_high`` 回填——用户已配置的判定线是「有缺陷」的那条，语义等价；
3. 删除 ``threshold_high`` / ``threshold_medium``（batch 模式重建表，兼容 SQLite）；
4. 按每个仓库的生效阈值把存量预测重分级为 HIGH / LOW，历史 ``MEDIUM`` 一并收敛。

``downgrade`` 反向重建两列（``threshold_high = defect_threshold``、``threshold_medium = 0.3``）；
风险等级保持二值，旧代码读 LOW 也能正常渲染，不需要回滚等级。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_defect_threshold"
down_revision: str | None = "0017_prediction_attributions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: 仓库未配置时的全局默认阈值，与 `Settings.defect_threshold` 保持一致。
GLOBAL_DEFAULT_THRESHOLD = 0.5


def _regrade_predictions(three_tier: bool = False) -> None:
    """按每个仓库的生效阈值重算存量预测等级（逐仓库执行，避免方言差异）。"""
    conn = op.get_bind()
    repository = sa.table(
        "repository",
        sa.column("id"),
        sa.column("defect_threshold"),
        sa.column("threshold_high"),
        sa.column("threshold_medium"),
    )
    commit = sa.table("commit", sa.column("id"), sa.column("repository_id"))
    prediction = sa.table(
        "prediction",
        sa.column("commit_id"),
        sa.column("risk_probability"),
        sa.column("risk_level"),
    )

    columns = [repository.c.id]
    columns.append(repository.c.threshold_high if three_tier else repository.c.defect_threshold)
    if three_tier:
        columns.append(repository.c.threshold_medium)

    for row in conn.execute(sa.select(*columns)).all():
        repository_id = row[0]
        if three_tier:
            high = GLOBAL_DEFAULT_THRESHOLD if row[1] is None else float(row[1])
            medium = 0.3 if row[2] is None else float(row[2])
            level = sa.case(
                (prediction.c.risk_probability >= high, "HIGH"),
                (prediction.c.risk_probability >= medium, "MEDIUM"),
                else_="LOW",
            )
        else:
            threshold = GLOBAL_DEFAULT_THRESHOLD if row[1] is None else float(row[1])
            level = sa.case(
                (prediction.c.risk_probability >= threshold, "HIGH"),
                else_="LOW",
            )
        commit_ids = sa.select(commit.c.id).where(commit.c.repository_id == repository_id)
        conn.execute(
            sa.update(prediction)
            .where(prediction.c.commit_id.in_(commit_ids))
            .values(risk_level=level)
        )


def upgrade() -> None:
    op.add_column("repository", sa.Column("defect_threshold", sa.Float(), nullable=True))
    op.execute(
        "UPDATE repository SET defect_threshold = threshold_high WHERE threshold_high IS NOT NULL"
    )
    with op.batch_alter_table("repository") as batch:
        batch.drop_column("threshold_medium")
        batch.drop_column("threshold_high")
    _regrade_predictions()


def downgrade() -> None:
    op.add_column("repository", sa.Column("threshold_high", sa.Float(), nullable=True))
    op.add_column("repository", sa.Column("threshold_medium", sa.Float(), nullable=True))
    op.execute(
        "UPDATE repository SET threshold_high = defect_threshold, threshold_medium = 0.3 "
        "WHERE defect_threshold IS NOT NULL"
    )
    with op.batch_alter_table("repository") as batch:
        batch.drop_column("defect_threshold")
    _regrade_predictions(three_tier=True)
