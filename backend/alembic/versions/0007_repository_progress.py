"""为 repository 补充分析进度列

Revision ID: 0007_repository_progress
Revises: 0006_commit_changed_lines
Create Date: 2026-10-27

## 为什么需要这一组列

`openspec/specs/repository-analysis/spec.md` 要求「返回每个仓库的任务状态与解析
进度」，但原表只有 `status`，没有任何进度信息——规格与实现不一致。

前端因此只能显示「排队中 / 已完成」几个字，用户无法判断任务是**在跑**还是
**卡住了**：本地曾出现一个仓库排队 7 天无人察觉的情况。

## 为什么要落库

worker 是独立进程。解析过程中的进度只存在它的内存里，而前端只能通过 API 读库，
所以必须写进表，另一个连接才看得见。

## 字段说明

- `stage`：`CLONE` / `PARSE`（见 `AnalysisStage`），为空表示尚未开始
- `progress_done`：当前阶段已完成的数量（克隆阶段恒为 0）
- `progress_total`：当前阶段的总量；克隆阶段不知道总提交数，故可空
- `progress_updated_at`：最后一次心跳。仅靠 done/total 无法区分「慢」与「卡死」，
  有了心跳，前端才能判断「多久没有进展」

默认值 0 而非 NULL：老仓库天然是"已完成 0 条待解析"，前端不必处理 NULL 分支。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_repository_progress"
down_revision: str | None = "0006_commit_changed_lines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("repository", sa.Column("stage", sa.String(20), nullable=True))
    op.add_column(
        "repository",
        sa.Column("progress_done", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("repository", sa.Column("progress_total", sa.Integer(), nullable=True))
    op.add_column("repository", sa.Column("progress_updated_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("repository", "progress_updated_at")
    op.drop_column("repository", "progress_total")
    op.drop_column("repository", "progress_done")
    op.drop_column("repository", "stage")
