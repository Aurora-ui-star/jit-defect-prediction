"""集成测试公共夹具与断言工具。

设计要点：
- 全部用例通过真实 HTTP 请求打到运行中的后端（默认 http://127.0.0.1:8000），
  不使用 TestClient，确保验证的是真实接口契约；
- 账号、仓库等测试数据由本套用例自建自清，不依赖执行顺序；
- 统一响应外壳为 {"code": 0, "message": "ok", "data": {...}}，
  业务错误为 {"code": "<STRING_CODE>", "message": "..."}（无 data 键），
  FastAPI 入参校验失败为 422 + {"detail": [...]}。

# === AI 辅助说明 ===
# 本文件为夹具与断言工具，不是测试用例文件。
# [手写]：夹具结构与断言口径由测试负责人确定
# 使用工具：DeepSeek
# 提示词见：prompts/integration_common_01.docx
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

import pytest
import requests

BASE_URL = os.environ.get("IT_BASE_URL", "http://127.0.0.1:8000")
API_PREFIX = "/api/v1"
DEFAULT_TIMEOUT = float(os.environ.get("IT_TIMEOUT", "60"))


class ApiClient:
    """薄封装：固定 base_url 与鉴权头，便于用例读起来像接口清单。"""

    def __init__(self, base_url: str, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})
        if token:
            self.session.headers.update({"Authorization": f"Bearer {token}"})

    def url(self, path: str) -> str:
        return f"{self.base_url}{API_PREFIX}{path}"

    def request(self, method: str, path: str, **kwargs):
        kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
        return self.session.request(method, self.url(path), **kwargs)

    def get(self, path: str, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs):
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs):
        return self.request("PUT", path, **kwargs)

    def delete(self, path: str, **kwargs):
        return self.request("DELETE", path, **kwargs)


def envelope(response) -> dict:
    """断言成功外壳并返回 data 段。"""
    content_type = response.headers.get("Content-Type", "")
    assert content_type.startswith("application/json"), (
        f"期望 JSON 响应，实际 Content-Type={content_type!r}，body={response.text[:200]}"
    )
    body = response.json()
    assert set(body) >= {"code", "message", "data"}, f"成功响应外壳缺字段：{body}"
    assert body["code"] == 0, f"业务码应为 0，实际 {body}"
    assert body["message"] == "ok", f"成功响应 message 应为 ok，实际 {body['message']!r}"
    assert isinstance(body["data"], dict), f"data 应为对象，实际 {type(body['data'])}"
    return body["data"]


def api_error(response, expected_status: int, expected_code: str) -> dict:
    """断言业务错误：HTTP 状态码 + 字符串错误码 + 中文提示。"""
    assert response.status_code == expected_status, (
        f"期望 HTTP {expected_status}，实际 {response.status_code}，body={response.text[:300]}"
    )
    body = response.json()
    assert "code" in body and "message" in body, f"错误响应外壳不符：{body}"
    assert body["code"] == expected_code, f"期望错误码 {expected_code}，实际 {body['code']}"
    assert isinstance(body["message"], str) and body["message"].strip(), "错误提示不能为空"
    assert body.get("data") is None, f"业务错误响应不应携带数据，实际 data={body.get('data')!r}"
    return body


def validation_error(response) -> list:
    """断言 FastAPI 入参校验失败（422 + detail 列表）。"""
    assert response.status_code == 422, (
        f"期望 422 入参校验失败，实际 {response.status_code}，body={response.text[:300]}"
    )
    body = response.json()
    assert "detail" in body and isinstance(body["detail"], list) and body["detail"], (
        f"422 响应应带 detail 列表：{body}"
    )
    for item in body["detail"]:
        assert "loc" in item and "msg" in item, f"detail 项缺 loc/msg：{item}"
    return body["detail"]


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture(scope="session")
def anon(base_url: str) -> ApiClient:
    """未登录客户端，用于验证鉴权拦截。"""
    return ApiClient(base_url)


@pytest.fixture(scope="session")
def account() -> dict:
    """本次运行使用的账号。

    租户隔离（change `add-tenant-isolation`）之后，每个账号只能看到自己名下的
    仓库/模型/数据集。原来这里无条件注册新账号，新账号名下一条数据都没有，
    于是所有依赖「已完成分析的仓库」的用例都会跳过或断言失败——不是接口坏了，
    是测试自己换了个空租户。

    所以改为：优先用 `IT_USERNAME` / `IT_PASSWORD` 指定一个**已有样本数据**的账号；
    没指定时才退回注册新账号（此时数据类用例会 skip，而不是假通过）。

    为什么不把账号密码写死在这里：仓库是私有的但会多人协作，凭证不进代码。
    运行时通过环境变量注入，见 run_all.py 的说明。
    """
    username = os.environ.get("IT_USERNAME")
    password = os.environ.get("IT_PASSWORD")
    if username and password:
        return {"username": username, "password": password, "existing": True}
    suffix = f"{int(time.time())}{uuid.uuid4().hex[:4]}"
    return {
        "username": f"it_{suffix}",
        "password": f"It-{suffix}!aA",
        "existing": False,
    }


@pytest.fixture(scope="session")
def token(base_url: str, account: dict) -> str:
    client = ApiClient(base_url)
    if not account.get("existing"):
        created = client.post("/auth/register", json=account)
        assert created.status_code in (200, 201), (
            f"注册测试账号失败：{created.status_code} {created.text}"
        )
    logged_in = client.post("/auth/login", json=account)
    assert logged_in.status_code == 200, (
        f"登录测试账号失败：{logged_in.status_code}；"
        "若设置了 IT_USERNAME/IT_PASSWORD，请确认该账号已存在且口令正确"
    )
    return envelope(logged_in)["token"]


@pytest.fixture(scope="session")
def client(base_url: str, token: str) -> ApiClient:
    return ApiClient(base_url, token)


@pytest.fixture(scope="session")
def other_client(base_url: str) -> ApiClient:
    """另一个租户的客户端，用于验证跨账号不可见（越权应返回 404）。

    独立注册，不与主账号共享任何数据；用例结束后由数据库里的账号记录自然留存，
    不影响业务数据（不写仓库、不写模型）。
    """
    suffix = f"{int(time.time())}{uuid.uuid4().hex[:4]}"
    creds = {"username": f"it_other_{suffix}", "password": f"Other-{suffix}!aA"}
    client = ApiClient(base_url)
    created = client.post("/auth/register", json=creds)
    assert created.status_code in (200, 201), (
        f"注册对照账号失败：{created.status_code} {created.text}"
    )
    logged_in = client.post("/auth/login", json=creds)
    assert logged_in.status_code == 200, "对照账号登录失败"
    return ApiClient(base_url, envelope(logged_in)["token"])


@pytest.fixture(scope="session")
def db_path() -> str:
    """测试库文件路径：仅用于构造/清理测试数据，不用于绕过接口断言。"""
    default = Path(__file__).resolve().parents[2] / "backend" / "var" / "jit_it.db"
    return os.environ.get("IT_DB_PATH", str(default))


@pytest.fixture(scope="session")
def done_repo(client: ApiClient) -> dict:
    """挑一个已完成分析且有提交的仓库，作为只读样本。"""
    response = client.get("/repositories", params={"page": 1, "size": 50})
    assert response.status_code == 200, response.text
    items = envelope(response)["items"]
    for item in items:
        if item.get("status") == "DONE" and int(item.get("commits") or 0) > 0:
            return item
    pytest.skip("当前库中没有已完成且有提交的仓库，依赖真实数据的用例跳过")


@pytest.fixture(scope="session")
def sample_commit(client: ApiClient, done_repo: dict) -> dict:
    """取一条带预测的提交，供提交详情 / 解释类用例使用。"""
    response = client.get(
        f"/repositories/{done_repo['id']}/predictions", params={"page": 1, "size": 1}
    )
    assert response.status_code == 200, response.text
    items = envelope(response)["items"]
    if not items:
        pytest.skip("该仓库尚无预测结果，跳过依赖预测数据的用例")
    return items[0]


@pytest.fixture()
def temp_repo(client: ApiClient):
    """按需创建临时仓库并在用例结束后删除，保证不残留数据。"""
    created_ids: list[int] = []

    def factory(url: str = "https://example.com/it-fixture/not-a-repo.git", **overrides):
        payload = {"url": url}
        payload.update(overrides)
        response = client.post("/repositories", json=payload)
        assert response.status_code in (200, 201, 202), (
            f"创建仓库失败：{response.status_code} {response.text[:300]}"
        )
        data = envelope(response)
        repo_id = data.get("id") or data.get("repository_id")
        assert isinstance(repo_id, int) and repo_id > 0, f"创建仓库未返回 id：{data}"
        created_ids.append(repo_id)
        return repo_id

    yield factory

    for repo_id in created_ids:
        client.delete(f"/repositories/{repo_id}")
