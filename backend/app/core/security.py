"""密码哈希与登录 token（B1）。

- 密码：PBKDF2-HMAC-SHA256 + 随机盐，存储格式 ``pbkdf2_sha256$迭代数$盐$摘要``；
- token：``base64url(payload).base64url(HMAC-SHA256(payload))``，payload 含
  ``uid`` 与 ``exp``。无状态、不依赖 JWT 库，进程重启后仍可校验。

设计见 `openspec/changes/add-platform-foundation/design.md` 的 D1 / D2。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import get_settings

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 120_000
SALT_BYTES = 16


def hash_password(password: str, *, iterations: int = ITERATIONS) -> str:
    """生成加盐密码哈希，返回可直接入库的字符串。"""
    salt = secrets.token_hex(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
    )
    return f"{ALGORITHM}${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """校验明文密码与存储哈希是否匹配；格式非法一律视为不匹配。"""
    try:
        algorithm, iterations, salt, expected = stored.split("$")
    except ValueError:
        return False
    if algorithm != ALGORITHM:
        return False
    try:
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), expected)


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(payload: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    return _encode(digest)


def create_token(user_id: int, *, ttl_hours: int | None = None) -> str:
    """为用户签发 token；默认有效期取配置里的 `token_ttl_hours`。"""
    settings = get_settings()
    ttl = settings.token_ttl_hours if ttl_hours is None else ttl_hours
    payload = _encode(
        json.dumps({"uid": user_id, "exp": int(time.time()) + ttl * 3600}).encode("utf-8")
    )
    return f"{payload}.{_sign(payload, settings.secret_key)}"


def parse_token(token: str) -> int | None:
    """校验 token 并返回用户 id；签名非法或已过期返回 None。"""
    try:
        payload, signature = token.split(".", 1)
    except ValueError:
        return None

    settings = get_settings()
    if not hmac.compare_digest(signature, _sign(payload, settings.secret_key)):
        return None
    try:
        data = json.loads(_decode(payload))
    except (ValueError, json.JSONDecodeError):
        return None

    if int(data.get("exp", 0)) < int(time.time()):
        return None
    user_id = data.get("uid")
    return int(user_id) if isinstance(user_id, int) else None
