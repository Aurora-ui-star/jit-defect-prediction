"""FastAPI 依赖：解析 Bearer token 并加载当前用户（B1）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.core.security import parse_token
from app.db.session import get_db
from app.models.user import User
from app.tenancy import Principal


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    """校验 `Authorization: Bearer <token>`；未登录或 token 非法返回 UNAUTHORIZED。"""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(ErrorCode.UNAUTHORIZED)

    token = authorization.split(" ", 1)[1].strip()
    user_id = parse_token(token)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise ApiError(ErrorCode.UNAUTHORIZED)
    return user


def get_principal(user: Annotated[User, Depends(get_current_user)]) -> Principal:
    """把登录用户包装成租户身份；接口层只依赖它来判断数据归属。"""
    return Principal(user_id=user.id, is_admin=False)


CurrentUser = Annotated[User, Depends(get_current_user)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


__all__ = ["CurrentUser", "PrincipalDep", "get_current_user", "get_principal"]
