"""commit 表的数据访问。唯一键为 (repository_id, commit_hash)。"""

from __future__ import annotations

from sqlalchemy import func, select

from app.models.commit import Commit
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = (
    "author",
    "committed_at",
    "lines_added",
    "lines_deleted",
    "files_changed",
    "modules",
    "changed_lines",
    "file_diffs",
    "is_defect_introducing",
    "defect_type",
)


class CommitRepo(BaseRepo[Commit]):
    """提交实体仓储。"""

    model = Commit

    def get_by_hash(self, repository_id: int, commit_hash: str) -> Commit | None:
        """按「仓库 + 提交哈希」取实体，即离线分析的幂等键。"""
        stmt = select(Commit).where(
            Commit.repository_id == repository_id,
            Commit.commit_hash == commit_hash,
        )
        return self.session.scalar(stmt)

    def get_by_hash_any_repository(
        self, commit_hash: str, *, repository_id: int | None = None
    ) -> Commit | None:
        """按提交哈希取实体，可限定仓库（API-04 提交哈希可能跨仓库重复）。

        未指定 `repository_id` 时取提交时间最近的一条，保证结果确定。
        """
        stmt = select(Commit).where(Commit.commit_hash == commit_hash)
        if repository_id is not None:
            stmt = stmt.where(Commit.repository_id == repository_id)
        stmt = stmt.order_by(Commit.committed_at.desc(), Commit.id.desc()).limit(1)
        return self.session.scalar(stmt)

    def count_by_repository(self, repository_id: int) -> int:
        """返回某仓库已解析的提交数。"""
        stmt = select(func.count()).select_from(Commit).where(Commit.repository_id == repository_id)
        return int(self.session.scalar(stmt) or 0)

    def list_by_repository(self, repository_id: int) -> list[Commit]:
        """按提交时间升序返回某仓库的全部提交。"""
        stmt = (
            select(Commit)
            .where(Commit.repository_id == repository_id)
            .order_by(Commit.committed_at)
        )
        return list(self.session.scalars(stmt))

    def upsert(self, commit: Commit) -> Commit:
        """按「仓库 + 提交哈希」幂等写入；重试不会产生重复行。"""
        existing = self.get_by_hash(commit.repository_id, commit.commit_hash)
        if existing is None:
            return self.add(commit)
        self.merge_fields(existing, commit, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
