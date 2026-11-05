"""commit —— 提交元数据与「是否引入缺陷」标签。"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntFK, BigIntPK

if TYPE_CHECKING:
    from app.models.feature_vector import FeatureVector
    from app.models.prediction import Prediction
    from app.models.repository import Repository


class Commit(Base):
    """一次代码提交。幂等键为 (repository_id, commit_hash)。"""

    __tablename__ = "commit"
    __table_args__ = (
        UniqueConstraint("repository_id", "commit_hash", name="uq_commit_repository_hash"),
        Index("ix_commit_committed_at", "committed_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    repository_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("repository.id", ondelete="CASCADE"), nullable=False
    )
    commit_hash: Mapped[str] = mapped_column(CHAR(40), nullable=False)
    author: Mapped[str | None] = mapped_column(String(100))
    committed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    lines_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lines_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_changed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 本次提交触及的模块（顶层目录；根目录文件记为 "(root)"），供按模块风险分布聚合。
    # 旧记录为 NULL，重新分析后回填；解析口径见 app/offline/modules.py。
    modules: Mapped[list[str] | None] = mapped_column(JSON)
    # 新增行的新文件侧行范围：{path: [[起始行, 行数], ...]}，供行级定位（API-09）使用。
    # 只存新增行：删除行在最新代码里没有可高亮的目标。旧记录为 NULL，重新分析后回填。
    changed_lines: Mapped[dict[str, list[list[int]]] | None] = mapped_column(JSON)
    # 文件 diff：{path: [{line, type, content, in_change}]}，供源码展示与行级高亮（B6）。
    # 旧数据为 NULL，重新分析后回填。
    file_diffs: Mapped[dict[str, list[dict]] | None] = mapped_column(JSON)
    is_defect_introducing: Mapped[bool | None] = mapped_column(Boolean)
    defect_type: Mapped[str | None] = mapped_column(String(40))
    # SZZ 溯源：回溯到该提交的修复提交列表（哈希 / 时间 / 作者 / 改动行数）。
    # 旧数据为 NULL，重新分析后回填；结构见 app/offline/pipeline.py 的 _label。
    szz_fix_commits: Mapped[list[dict] | None] = mapped_column(JSON)

    repository: Mapped[Repository] = relationship(back_populates="commits")
    feature_vector: Mapped[FeatureVector | None] = relationship(
        back_populates="commit", cascade="all, delete-orphan"
    )
    predictions: Mapped[list[Prediction]] = relationship(
        back_populates="commit", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Commit {self.commit_hash[:8]} defect={self.is_defect_introducing}>"
