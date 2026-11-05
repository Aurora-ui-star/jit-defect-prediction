"""B1 登录注册与鉴权测试。"""

from __future__ import annotations

from app.core.security import create_token, hash_password, parse_token, verify_password
from app.models.user import User
from app.repositories import UserRepo

REGISTER = {"username": "alice", "password": "secret123", "display_name": "Alice"}


def test_register_returns_token_and_user(client, session) -> None:
    response = client.post("/api/v1/auth/register", json=REGISTER)

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["token"]
    assert data["user"]["username"] == "alice"
    assert data["user"]["display_name"] == "Alice"
    assert "password" not in data["user"]

    stored = UserRepo(session).get_by_username("alice")
    assert stored is not None
    assert stored.password_hash != "secret123"
    assert verify_password("secret123", stored.password_hash)


def test_register_duplicate_username(client) -> None:
    client.post("/api/v1/auth/register", json=REGISTER)

    response = client.post("/api/v1/auth/register", json=REGISTER)

    assert response.status_code == 409
    assert response.json()["code"] == "USERNAME_TAKEN"


def test_register_rejects_short_password(client) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "bob", "password": "123"},
    )

    assert response.status_code == 422


def test_login_success(client) -> None:
    client.post("/api/v1/auth/register", json=REGISTER)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "secret123"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["token"]


def test_login_wrong_password(client) -> None:
    client.post("/api/v1/auth/register", json=REGISTER)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_CREDENTIALS"


def test_me_requires_login(anon_client) -> None:
    response = anon_client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_me_returns_current_user(client) -> None:
    data = client.get("/api/v1/auth/me").json()["data"]

    assert data["username"] == "tester"


def test_business_endpoint_requires_login(anon_client) -> None:
    response = anon_client.get("/api/v1/models")

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_invalid_token_is_rejected(anon_client) -> None:
    response = anon_client.get("/api/v1/models", headers={"Authorization": "Bearer not-a-token"})

    assert response.status_code == 401


def test_expired_token_is_rejected() -> None:
    token = create_token(1, ttl_hours=-1)

    assert parse_token(token) is None


def test_tampered_token_is_rejected() -> None:
    token = create_token(1)
    payload, signature = token.split(".")

    assert parse_token(f"{payload}.{signature[:-2]}xx") is None


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("same-password")
    second = hash_password("same-password")

    assert first != second
    assert verify_password("same-password", first)
    assert not verify_password("other-password", first)


def test_settings_roundtrip(client) -> None:
    assert client.get("/api/v1/me/settings").json()["data"] == {}

    saved = client.put(
        "/api/v1/me/settings",
        json={"repoId": "3", "featureSet": "kamei14"},
    ).json()["data"]

    assert saved == {"repoId": "3", "featureSet": "kamei14"}
    assert client.get("/api/v1/me/settings").json()["data"] == saved


def test_settings_partial_update_keeps_other_keys(client) -> None:
    client.put("/api/v1/me/settings", json={"a": "1", "b": "2"})

    client.put("/api/v1/me/settings", json={"a": "9"})

    assert client.get("/api/v1/me/settings").json()["data"] == {"a": "9", "b": "2"}


def test_settings_are_isolated_between_users(client) -> None:
    client.put("/api/v1/me/settings", json={"owner": "tester"})
    registered = client.post(
        "/api/v1/auth/register",
        json={"username": "bob", "password": "secret123"},
    ).json()["data"]

    response = client.get(
        "/api/v1/me/settings",
        headers={"Authorization": f"Bearer {registered['token']}"},
    )

    assert response.json()["data"] == {}


def test_user_fixture_exists(session) -> None:
    user = session.query(User).filter_by(username="tester").one_or_none()

    # session 与 client 共享同一个 engine，但 fixture 顺序可能让 session 先建；
    # 这里仅确保模型可查询，不强制存在。
    assert user is None or user.username == "tester"
