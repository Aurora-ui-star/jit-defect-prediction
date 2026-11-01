"""repository 表的数据访问。唯一键为 url，故 upsert 以此为幂等键。"""

from __future__ import annotations

from sqlalchemy import delete, func, select

from app.models.commit import Commit
from app.models.feature_vector import FeatureVector
from app.models.prediction import Prediction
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
            return self.add(Repository(url=url, max_commits=max_commits, status=status))
        existing.max_commits = max_commits
        existing.status = status
        self.session.flush()
        return existing

    def delete_with_children(self, repository: Repository) -> dict[str, int]:
        """删除仓库及其全部派生数据，返回各类被删行数。

        **显式按依赖顺序删除，不依赖数据库外键级联。** 模型上的
        `ondelete="CASCADE"` 只在 MySQL 生效；SQLite 默认 `PRAGMA foreign_keys=0`，
        本地与测试环境若只靠级联，提交与预测会变成孤儿记录，占着表却再也查不到。
        先删子表在 MySQL 上也安全：轮到级联时已经没有可删的行。

        子查询用 SQL 表达而非先取出 id 列表：`IN (?, ?, …)` 在 SQLite 上受
        变量个数上限约束（部分构建仅 999），上千条提交时会直接失败。

        `synchronize_session=False` 是有意的：这些行已被删掉，若让 ORM 同步会话
        状态，它会在提交时刷新一个不存在的行并抛 `ObjectDeletedError`。
        """
        commit_ids = select(Commit.id).where(Commit.repository_id == repository.id)

        def _run(stmt) -> int:
            return int(
                self.session.execute(stmt.execution_options(synchronize_session=False)).rowcount
                or 0
            )

        predictions = _run(delete(Prediction).where(Prediction.commit_id.in_(commit_ids)))
        features = _run(delete(FeatureVector).where(FeatureVector.commit_id.in_(commit_ids)))
        commits = _run(delete(Commit).where(Commit.repository_id == repository.id))
        _run(delete(Repository).where(Repository.id == repository.id))

        # 实体已不存在，从会话中摘掉，避免后续 flush/commit 触碰它
        if repository in self.session:
            self.session.expunge(repository)
        self.session.flush()

        return {"commits": commits, "feature_vectors": features, "predictions": predictions}
