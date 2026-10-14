"""repository 表的数据访问。唯一键为 url，故 upsert 以此为幂等键。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.repository import Repository, TaskStatus
from app.repositories.base import BaseRepo


class RepositoryRepo(BaseRepo[Repository]):
    """仓库实体仓储。"""

    model = Repository

    def get_by_url(self, url: str) -> Repository | None:
        """按仓库地址取实体（url 上有唯一约束）。"""
        return self.session.scalar(select(Repository).where(Repository.url == url))

    def list_by_status(self, status: str) -> list[Repository]:
        """按任务状态过滤，主键升序。"""
        stmt = select(Repository).where(Repository.status == status).order_by(Repository.id)
        return list(self.session.scalars(stmt))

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
            return self.add(Repository(url=url, max_commits=max_commits, status=status))
        existing.max_commits = max_commits
        existing.status = status
        self.session.flush()
        return existing
