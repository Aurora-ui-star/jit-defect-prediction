"""user_setting 表的数据访问：按用户读写键值设置。"""

from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy import select

from app.models.user_setting import UserSetting
from app.repositories.base import BaseRepo


class UserSettingRepo(BaseRepo[UserSetting]):
    """用户设置仓储。"""

    model = UserSetting

    def get_all(self, user_id: int) -> dict[str, str]:
        """返回某用户的全部设置；没有保存过时为空字典。"""
        stmt = select(UserSetting).where(UserSetting.user_id == user_id)
        return {row.key: row.value for row in self.session.scalars(stmt)}

    def merge(self, user_id: int, patch: Mapping[str, str]) -> dict[str, str]:
        """按 key 合并式更新：只覆盖提交的键，其余保持不变。"""
        existing = {
            row.key: row
            for row in self.session.scalars(
                select(UserSetting).where(UserSetting.user_id == user_id)
            )
        }
        for key, value in patch.items():
            if key in existing:
                existing[key].value = value
            else:
                self.session.add(UserSetting(user_id=user_id, key=key, value=value))
        self.session.flush()
        return self.get_all(user_id)
