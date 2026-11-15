"""repository 表的数据访问。唯一键为 url，故 upsert 以此为幂等键。"""

from __future__ import annotations

from sqlalchemy import func, select

from app.models.repository import Repository, TaskStatus
from app.repositories.base import BaseRepo


class RepositoryRepo(BaseRepo[Repository]):
    """仓库实体仓储。"""

    model = Repository

    def get_by_url(self, url: str) -> Repository | None:
        """按仓库地址取实体（url 上有唯一约束）。"""
        return self.session.scalar(select(Repository).where(Repository.url == url))

    def _next_sequence_no(self) -> int:
        """返回下一个用户可见序号；与可能断层的主键无关。"""
        current = self.session.scalar(select(func.max(Repository.sequence_no)))
        return int(current or 0) + 1

    def list_by_status(self, status: str) -> list[Repository]:
        """按任务状态过滤，主键升序。"""
        stmt = select(Repository).where(Repository.status == status).order_by(Repository.id)
        return list(self.session.scalars(stmt))

    def page_recent(
        self,
        *,
        status: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Repository], int]:
        """按创建时间倒序分页返回仓库，可选按任务状态过滤。

        返回 (当前页记录, 过滤后的总记录数)，供 API-02 使用。
        """
        conditions = []
        if status:
            conditions.append(Repository.status == status)

        count_stmt = select(func.count()).select_from(Repository)
        page_stmt = select(Repository)
        for condition in conditions:
            count_stmt = count_stmt.where(condition)
            page_stmt = page_stmt.where(condition)

        total = int(self.session.scalar(count_stmt) or 0)
        rows = list(
            self.session.scalars(
                page_stmt.order_by(Repository.created_at.desc(), Repository.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return rows, total

    def upsert(
        self,
        url: str,
        *,
        max_commits: int = 2000,
        status: str = TaskStatus.QUEUED.value,
    ) -> Repository:
        """按 url 幂等写入：已存在则复用既有记录并刷新参数，不新建行。"""
        existing = self.get_by_url(url)
        if existing is None:
            return self.add(
                Repository(
                    url=url,
                    sequence_no=self._next_sequence_no(),
                    max_commits=max_commits,
                    status=status,
                )
            )
        if existing.sequence_no is None:
            existing.sequence_no = self._next_sequence_no()
        existing.max_commits = max_commits
        existing.status = status
        self.session.flush()
        return existing
