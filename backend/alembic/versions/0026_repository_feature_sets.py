"""仓库增加接入时选定的特征集（可多选）。

需求：接入仓库时就要决定这个仓库能用哪几套特征训练，之后的训练页与数据集页
只提供这几套。此前特征集只在训练时选，同一个仓库可以先后用不同特征集训练，
模型之间的口径对不上，横向比较也就没有意义。

存 JSON 数组：读出来直接是列表，不用在每个调用点拆字符串；新增特征集时也不必
改表结构（与枚举列的取舍见 models/repository.py 的注释）。

老数据回填 `["kamei14"]`：这是原先的默认值，所有既有仓库的训练记录都是它
（或有语义的 `kamei14+semantic`，但那属于同一族的超集）。回填成 kamei14
不会让已有仓库的训练选项变少。

编号跳过了 0025：历史上分支里出现过 `0025_add_system_settings`，虽然没合进
dev，但已有本地库把版本号记成了它。用同一编号会让人分不清是哪一个。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0026_repository_feature_sets"
down_revision = "0024_dataset_sample_author"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # server_default 让已有行直接拿到 ["kamei14"]，不必再写一条 UPDATE。
    # 用 text() 而不是字符串：JSON 列的默认值要原样落到 SQL 里。
    op.add_column(
        "repository",
        sa.Column(
            "feature_sets",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[\"kamei14\"]'"),
        ),
    )


def downgrade() -> None:
    with op.batch_alter_table("repository") as batch:
        batch.drop_column("feature_sets")
