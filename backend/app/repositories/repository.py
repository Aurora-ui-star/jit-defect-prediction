"""repository 表的数据访问。

唯一键为 `(owner_id, url)`：同一账号重复接入同一地址是幂等的，不同账号各自一份。
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, func, or_, select

from app.models.repository import Repository, TaskStatus
from app.repositories.base import BaseRepo
from app.tenancy import tenancy_enabled


class RepositoryRepo(BaseRepo[Repository]):
    """仓库实体仓储。

    归属相关的读写方法都要求显式传 `owner_id`；传 None 表示「不按归属过滤」
    （worker 等内部链路），这样「放宽了校验」在调用点可见。
    """

    model = Repository

    def _scope(self, owner_id: int | None) -> list[ColumnElement[bool]]:
        if owner_id is None or not tenancy_enabled():
            return []
        return [or_(Repository.owner_id == owner_id, Repository.owner_id.is_(None))]

    def get_owned(self, repository_id: int, owner_id: int | None = None) -> Repository | None:
        """按主键取仓库，并按归属过滤（None = 不过滤）。"""
        conditions = [Repository.id == repository_id, *self._scope(owner_id)]
        return self.session.scalar(select(Repository).where(*conditions))

    def get_by_url(self, url: str, owner_id: int | None = None) -> Repository | None:
        """按 (owner_id, url) 取实体。"""
        conditions = [Repository.url == url, *self._scope(owner_id)]
        return self.session.scalar(select(Repository).where(*conditions))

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
        owner_id: int | None = None,
    ) -> tuple[list[Repository], int]:
        """按创建时间倒序分页返回仓库，可选按任务状态与归属过滤。

        返回 (当前页记录, 过滤后的总记录数)，供 API-02 使用。
        """
        conditions: list[ColumnElement[bool]] = self._scope(owner_id)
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
        owner_id: int | None = None,
        max_commits: int = 2000,
        status: str = TaskStatus.QUEUED.value,
        skip_labeling: bool | None = None,
        feature_sets: list[str] | None = None,
    ) -> Repository:
        """按 (owner_id, url) 幂等写入：已存在则复用既有记录并刷新参数，不新建行。

        `skip_labeling` 与 `feature_sets` 为 None 时：
        新建仓库取默认值（False / kamei14），已存在仓库保留原设置。
        """
        existing = self.get_by_url(url, owner_id)
        if existing is None:
            return self.add(
                Repository(
                    url=url,
                    owner_id=owner_id,
                    sequence_no=self._next_sequence_no(),
                    max_commits=max_commits,
                    status=status,
                    skip_labeling=bool(skip_labeling),
                    feature_sets=(list(feature_sets) if feature_sets is not None else ["kamei14"]),
                )
            )
        if existing.sequence_no is None:
            existing.sequence_no = self._next_sequence_no()
        existing.max_commits = max_commits
        existing.status = status
        if skip_labeling is not None:
            existing.skip_labeling = skip_labeling
        if feature_sets is not None:
            existing.feature_sets = list(feature_sets)
        self.session.flush()
        return existing
