"""仓库增加接入时选定的特征集（可多选）。

需求：接入仓库时就要决定这个仓库能用哪几套特征训练，之后的训练页与数据集页
只提供这几套。此前特征集只在训练时选，同一个仓库可以先后用不同特征集训练，
模型之间的口径对不上，横向比较也就没有意义。

存 JSON 数组：读出来直接是列表，不用在每个调用点拆字符串；新增特征集时也不必
改表结构（与枚举列的取舍见 models/repository.py 的注释）。

老数据回填 `["kamei14"]`：这是原先的默认值，所有既有仓库的训练记录都是它
（或有语义的 `kamei14+semantic`，但那属于同一族的超集）。回填成 kamei14
不会让已有仓库的训练选项变少。

为什么不写 `server_default`：MySQL 8 不允许 JSON 列带字面量默认值
（`ERROR 1101: BLOB, TEXT, GEOMETRY or JSON column can't have a default value`），
只支持 8.0.13+ 的表达式默认；而表达式默认 SQLite 又不认。所以这里走
「加可空列 → 回填 → 收紧为 NOT NULL」，两个数据库都能执行。

接在 dev 的 `0025_feature_vector_nullable` 之后：本分支起草时 0025 还没合进 dev，
现在合入后会与 dev 形成两个 head（`Multiple head revisions ...`），所以把
down_revision 从 0024 改到 0025，保持单链。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0026_repository_feature_sets"
down_revision = "0025_feature_vector_nullable"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repository", sa.Column("feature_sets", sa.JSON(), nullable=True))

    # 回填既有行：MySQL 用 JSON_ARRAY 构造真正的 JSON 值，SQLite 直接写 JSON 文本。
    bind = op.get_bind()
    if bind.dialect.name == "mysql":
        bind.execute(
            sa.text(
                "UPDATE repository SET feature_sets = JSON_ARRAY('kamei14') "
                "WHERE feature_sets IS NULL"
            )
        )
    else:
        bind.execute(
            sa.text(
                "UPDATE repository SET feature_sets = '[\"kamei14\"]' WHERE feature_sets IS NULL"
            )
        )

    with op.batch_alter_table("repository") as batch:
        batch.alter_column("feature_sets", existing_type=sa.JSON(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("repository") as batch:
        batch.drop_column("feature_sets")
