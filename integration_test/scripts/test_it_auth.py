"""IT-009~IT-028 认证与个人设置端点（注册 / 登录 / 当前用户 / 设置读写）。

# === AI 辅助说明 ===
# 本文件共 20 条测试用例
# [AI生成]：14 条
# [AI生成-人工修改]：6 条（鉴权隔离、密码长度与用户名模式等断言由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_auth_01.docx
"""

from __future__ import annotations

import time
import uuid

import pytest

from conftest import ApiClient, api_error, envelope, validation_error


def _fresh_account(base_url: str) -> tuple[dict, str]:
    """注册一个全新账号并登录，返回 (账号信息, 令牌)；用于需要状态隔离的用例。"""
    suffix = f"{int(time.time())}{uuid.uuid4().hex[:5]}"
    account = {"username": f"it_{suffix}", "password": f"It-{suffix}!aA"}
    client = ApiClient(base_url)
    created = client.post("/auth/register", json=account)
    assert created.status_code in (200, 201), created.text
    logged_in = client.post("/auth/login", json=account)
    assert logged_in.status_code == 200, logged_in.text
    return account, envelope(logged_in)["token"]


# ---------------------------------------------------------------- 注册
def test_it_009_register_normal(anon):
    """IT-009 注册：合法用户名与密码返回 201，并直接下发可用令牌。[AI生成]"""
    suffix = f"{int(time.time())}{uuid.uuid4().hex[:5]}"
    account = {"username": f"it_{suffix}", "password": f"It-{suffix}!aA"}

    response = anon.post("/auth/register", json=account)

    assert response.status_code == 201, response.text
    data = envelope(response)
    assert set(data) >= {"token", "user"}, f"注册响应缺字段：{sorted(data)}"
    assert isinstance(data["token"], str) and len(data["token"]) > 20
    user = data["user"]
    assert user["username"] == account["username"], "注册返回的用户名应与会话一致"
    assert isinstance(user["id"], int) and user["id"] > 0
    # 未显式传 display_name 时默认回填用户名
    assert user.get("display_name") in (None, account["username"])


def test_it_010_register_missing_password(anon):
    """IT-010 注册：缺少 password 字段返回 422。[AI生成]"""
    validation_error(anon.post("/auth/register", json={"username": f"u{int(time.time())}"}))


def test_it_011_register_invalid_username(anon):
    """IT-011 注册：用户名不符合 ^[A-Za-z0-9_]{3,50}$ 返回 422。[AI生成]"""
    detail = validation_error(anon.post("/auth/register", json={"username": "ab", "password": "Abcdef12"}))
    assert any(item["type"] == "string_pattern_mismatch" for item in detail), detail


def test_it_012_register_boundary_password_length(anon):
    """IT-012 注册：密码 5 位被拒（422）、6 位为下界可注册（201）。[AI生成-人工修改]"""
    suffix = f"{int(time.time())}{uuid.uuid4().hex[:5]}"
    too_short = anon.post("/auth/register", json={"username": f"it_{suffix}", "password": "Abc12"})
    detail = validation_error(too_short)
    assert any(item["type"] == "string_too_short" for item in detail), detail

    at_bound = anon.post("/auth/register", json={"username": f"it_{suffix}", "password": "Abc123"})
    assert at_bound.status_code == 201, at_bound.text


# ---------------------------------------------------------------- 登录
def test_it_013_login_normal(anon, account):
    """IT-013 登录：正确凭证返回令牌与用户信息。[AI生成]"""
    response = anon.post("/auth/login", json=account)

    assert response.status_code == 200
    data = envelope(response)
    assert isinstance(data["token"], str) and data["token"].count(".") == 1
    assert data["user"]["username"] == account["username"]


def test_it_014_login_missing_password(anon, account):
    """IT-014 登录：缺少 password 返回 422。[AI生成]"""
    validation_error(anon.post("/auth/login", json={"username": account["username"]}))


def test_it_015_login_wrong_password(anon, account):
    """IT-015 登录：密码错误返回 401 INVALID_CREDENTIALS，且不泄露账号是否存在。[AI生成]"""
    api_error(
        anon.post("/auth/login", json={"username": account["username"], "password": "definitely-wrong"}),
        401,
        "INVALID_CREDENTIALS",
    )


def test_it_016_login_boundary_unknown_user(anon, account):
    """IT-016 登录：不存在的账号与密码错误返回同一错误码（不暴露账号枚举）。[AI生成-人工修改]"""
    unknown = anon.post("/auth/login", json={"username": f"nobody_{int(time.time())}", "password": "Abcdef12"})
    wrong = anon.post("/auth/login", json={"username": account["username"], "password": "Abcdef12"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["code"] == wrong.json()["code"] == "INVALID_CREDENTIALS"


# ---------------------------------------------------------------- 当前用户
def test_it_017_me_normal(client, account):
    """IT-017 当前用户：返回 id、用户名与创建时间。[AI生成]"""
    response = client.get("/auth/me")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"id", "username", "created_at"}, f"字段不足：{sorted(data)}"
    assert data["username"] == account["username"]
    assert isinstance(data["id"], int) and data["id"] > 0


def test_it_018_me_missing_auth(anon):
    """IT-018 当前用户：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/auth/me"), 401, "UNAUTHORIZED")


def test_it_019_me_forged_token(anon):
    """IT-019 当前用户：伪造/篡改令牌返回 401，不能降级为匿名。[AI生成]"""
    headers = {"Authorization": "Bearer eyJ1aWQiOiA5OTk5LCAiZXhwIjogNDA3MDkwODgwMH0.forged-signature"}
    api_error(anon.get("/auth/me", headers=headers), 401, "UNAUTHORIZED")


def test_it_020_me_boundary_accounts_isolated(base_url):
    """IT-020 当前用户：两个账号各自返回自己的身份，不串号。[AI生成-人工修改]"""
    account_a, token_a = _fresh_account(base_url)
    account_b, token_b = _fresh_account(base_url)

    me_a = envelope(ApiClient(base_url, token_a).get("/auth/me"))
    me_b = envelope(ApiClient(base_url, token_b).get("/auth/me"))

    assert me_a["username"] == account_a["username"]
    assert me_b["username"] == account_b["username"]
    assert me_a["id"] != me_b["id"], "两个账号的 id 不应相同"


# ---------------------------------------------------------------- 设置读取
def test_it_021_settings_get_normal(base_url):
    """IT-021 读取设置：新账号返回空设置对象（不计为错误）。[AI生成]"""
    _, token = _fresh_account(base_url)
    response = ApiClient(base_url, token).get("/me/settings")

    assert response.status_code == 200
    data = envelope(response)
    assert isinstance(data, dict)
    assert data == {}, f"新账号的设置为空，实际 {data}"


def test_it_022_settings_get_missing_auth(anon):
    """IT-022 读取设置：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/me/settings"), 401, "UNAUTHORIZED")


def test_it_023_settings_get_forged_token(anon):
    """IT-023 读取设置：伪造令牌返回 401。[AI生成]"""
    api_error(
        anon.get("/me/settings", headers={"Authorization": "Bearer aaa.bbb.ccc"}),
        401,
        "UNAUTHORIZED",
    )


def test_it_024_settings_get_boundary_after_write(base_url):
    """IT-024 读取设置：写入后再读取，返回写入的值（持久化生效）。[AI生成-人工修改]"""
    _, token = _fresh_account(base_url)
    client = ApiClient(base_url, token)

    saved = client.put("/me/settings", json={"theme": "dark"})
    assert saved.status_code == 200, saved.text
    envelope(saved)

    data = envelope(client.get("/me/settings"))
    assert data.get("theme") == "dark", f"设置未持久化：{data}"


# ---------------------------------------------------------------- 设置写入
def test_it_025_settings_put_normal(base_url):
    """IT-025 保存设置：合法键值返回 200 并回显设置对象。[AI生成]"""
    _, token = _fresh_account(base_url)
    client = ApiClient(base_url, token)
    response = client.put("/me/settings", json={"theme": "light"})

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert data.get("theme") == "light", f"保存后应回显写入值，实际 {data}"


def test_it_026_settings_put_missing_auth(anon):
    """IT-026 保存设置：不携带令牌返回 401。[AI生成]"""
    api_error(anon.put("/me/settings", json={"theme": "dark"}), 401, "UNAUTHORIZED")


def test_it_027_settings_put_invalid_body(base_url):
    """IT-027 保存设置：请求体不是对象、或值类型非字符串时返回 422。[AI生成]"""
    _, token = _fresh_account(base_url)
    client = ApiClient(base_url, token)

    detail = validation_error(client.put("/me/settings", json="not-a-dict"))
    assert any(item["type"] == "dict_type" for item in detail), detail

    detail = validation_error(client.put("/me/settings", json={"theme": 123}))
    assert any(item["type"] == "string_type" for item in detail), detail


def test_it_028_settings_put_boundary_empty(client):
    """IT-028 保存设置：空对象是合法输入，语义为「不改动」，返回当前设置。[AI生成-人工修改]

    接口是**合并式**保存（只覆盖提交的键），所以 `{}` 不是「清空」而是空操作。
    原断言写 `== {}`，只在账号从没存过设置时成立；一旦这个账号在真实使用中
    存过主题/侧栏状态，断言就失败——错的是断言，不是接口。
    这里改为先读、再提交空对象、断言两者一致：既验证「空输入不报错」，
    也验证「空输入不误改数据」，且不依赖账号是否干净。
    """
    before = envelope(client.get("/me/settings"))
    response = client.put("/me/settings", json={})

    assert response.status_code == 200, response.text
    assert envelope(response) == before, "空对象应视为空操作，不得改动已有设置"


def token_request(base_url: str, account: dict) -> str:
    """用既有账号换一个令牌（供需要独立会话的用例使用）。"""
    client = ApiClient(base_url)
    response = client.post("/auth/login", json=account)
    assert response.status_code == 200, response.text
    return envelope(response)["token"]
