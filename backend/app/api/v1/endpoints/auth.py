"""B1 用户注册 / 登录 / 当前用户 / 用户设置。

契约见 `openspec/changes/add-auth-and-console-shell/specs/user-access/spec.md`。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.errors import ApiError, ErrorCode, success
from app.core.security import create_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.repositories import UserRepo, UserSettingRepo

router = APIRouter(tags=["auth"])

DbSession = Annotated[Session, Depends(get_db)]

USERNAME_PATTERN = r"^[A-Za-z0-9_]{3,50}$"


class RegisterRequest(BaseModel):
    """注册请求：用户名 3~50 位字母数字下划线，密码至少 6 位。"""

    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=6, max_length=128)
    display_name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    """登录请求。"""

    username: str
    password: str


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/auth/register", summary="注册", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession) -> dict:
    """创建账号并直接返回 token；用户名重复返回 USERNAME_TAKEN。"""
    repo = UserRepo(db)
    if repo.get_by_username(payload.username) is not None:
        raise ApiError(ErrorCode.USERNAME_TAKEN)

    user = repo.add(
        User(
            username=payload.username,
            password_hash=hash_password(payload.password),
            display_name=payload.display_name or payload.username,
        )
    )
    db.commit()
    db.refresh(user)
    return success({"token": create_token(user.id), "user": _user_payload(user)})


@router.post("/auth/login", summary="登录")
def login(payload: LoginRequest, db: DbSession) -> dict:
    """校验用户名与密码；失败统一返回 INVALID_CREDENTIALS，不区分哪一项错。"""
    user = UserRepo(db).get_by_username(payload.username)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise ApiError(ErrorCode.INVALID_CREDENTIALS)
    return success({"token": create_token(user.id), "user": _user_payload(user)})


@router.get("/auth/me", summary="当前用户")
def me(user: Annotated[User, Depends(get_current_user)]) -> dict:
    """返回当前登录用户信息。"""
    return success(_user_payload(user))


@router.get("/me/settings", summary="读取用户设置")
def get_settings(
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """返回当前用户保存的全部设置；未保存过时为空对象。"""
    return success(UserSettingRepo(db).get_all(user.id))


@router.put("/me/settings", summary="保存用户设置")
def put_settings(
    payload: dict[str, str],
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """按 key 合并式保存：只覆盖提交的键，未提交的键保持不变。"""
    merged = UserSettingRepo(db).merge(user.id, payload)
    db.commit()
    return success(merged)


__all__ = ["router"]
