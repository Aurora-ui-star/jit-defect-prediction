"""user_setting —— 用户级键值设置（图 3① 注：关闭重开恢复设置）。"""

from __future__ import annotations

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntFK, BigIntPK


class UserSetting(Base):
    """一条用户设置；`(user_id, key)` 唯一。"""

    __tablename__ = "user_setting"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_user_setting_user_key"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(50), nullable=False)
    value: Mapped[str] = mapped_column(String(2000), nullable=False, default="")

    def __repr__(self) -> str:
        return f"<UserSetting user={self.user_id} key={self.key!r}>"
