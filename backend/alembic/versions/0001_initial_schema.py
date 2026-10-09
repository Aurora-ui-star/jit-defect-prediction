"""初始表结构：repository / commit / feature_vector / model_run / prediction

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-10-09

字段、约束与索引严格对齐《产品设计文档》「五、详细设计 → 3. 数据库表的设计」。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer, "sqlite")
NOW = sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    op.create_table(
        "repository",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column("url", sa.String(255), nullable=False),
        sa.Column("default_branch", sa.String(100), nullable=True),
        sa.Column("max_commits", sa.Integer(), nullable=False, server_default="2000"),
        sa.Column("status", sa.String(20), nullable=False, server_default="QUEUED"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("last_analyzed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("url", name="uq_repository_url"),
    )

    op.create_table(
        "commit",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "repository_id",
            BIGINT,
            sa.ForeignKey("repository.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_hash", sa.CHAR(40), nullable=False),
        sa.Column("author", sa.String(100), nullable=True),
        sa.Column("committed_at", sa.DateTime(), nullable=False),
        sa.Column("lines_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lines_deleted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("files_changed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_defect_introducing", sa.Boolean(), nullable=True),
        sa.UniqueConstraint("repository_id", "commit_hash", name="uq_commit_repository_hash"),
    )
    op.create_index("ix_commit_committed_at", "commit", ["committed_at"])

    op.create_table(
        "feature_vector",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "commit_id",
            BIGINT,
            sa.ForeignKey("commit.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("f1_ns", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f2_nd", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f3_nf", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f4_entropy", sa.Float(), nullable=False, server_default="0"),
        sa.Column("f5_la", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f6_ld", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f7_lt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f8_fix", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("f9_ndev", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("f10_age", sa.Float(), nullable=False, server_default="0"),
        sa.Column("f11_sexp", sa.Float(), nullable=False, server_default="0"),
        sa.Column("f12_rexp", sa.Float(), nullable=False, server_default="0"),
        sa.Column("f13_exp", sa.Float(), nullable=False, server_default="0"),
        sa.Column("f14_sctr", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("extracted_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.UniqueConstraint("commit_id", name="uq_feature_vector_commit"),
    )

    op.create_table(
        "model_run",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("model_type", sa.String(40), nullable=False),
        sa.Column("trained_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.Column("auc", sa.Float(), nullable=True),
        sa.Column("f1", sa.Float(), nullable=True),
        sa.Column("recall_at_20pct_loc", sa.Float(), nullable=True),
        sa.Column("popt", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="0"),
    )
    op.create_index("ix_model_run_trained_at", "model_run", ["trained_at"])

    op.create_table(
        "prediction",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column(
            "commit_id",
            BIGINT,
            sa.ForeignKey("commit.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "model_run_id",
            BIGINT,
            sa.ForeignKey("model_run.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("risk_probability", sa.Float(), nullable=False),
        sa.Column("risk_level", sa.String(10), nullable=False),
        sa.Column("top_factors", sa.JSON(), nullable=True),
        sa.Column("predicted_at", sa.DateTime(), nullable=False, server_default=NOW),
        sa.UniqueConstraint("commit_id", "model_run_id", name="uq_prediction_commit_model"),
    )
    op.create_index("ix_prediction_risk_probability", "prediction", ["risk_probability"])


def downgrade() -> None:
    op.drop_index("ix_prediction_risk_probability", table_name="prediction")
    op.drop_table("prediction")
    op.drop_index("ix_model_run_trained_at", table_name="model_run")
    op.drop_table("model_run")
    op.drop_table("feature_vector")
    op.drop_index("ix_commit_committed_at", table_name="commit")
    op.drop_table("commit")
    op.drop_table("repository")
