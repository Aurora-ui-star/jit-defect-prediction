"""user 表的数据访问。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.user import User
from app.repositories.base import BaseRepo


class UserRepo(BaseRepo[User]):
    """登录账号仓储。"""

    model = User

    def get_by_username(self, username: str) -> User | None:
        """按用户名取账号；用户名唯一。"""
        return self.session.scalar(select(User).where(User.username == username))
