"""集成测试的公共夹具（pytest）。"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
import requests

from test_support.server import current_user_id, db_factory, register_and_login, running_server


@pytest.fixture(scope="session")
def backend(tmp_path_factory) -> dict:
    """独立临时数据库 + 真实 uvicorn 进程。"""
    root = tmp_path_factory.mktemp("integration")
    db_path = root / "it.db"
    models_dir = root / "models"
    with running_server(db_path, models_dir) as base_url:
        yield {"base_url": base_url, "db_path": db_path, "models_dir": models_dir}


@pytest.fixture(scope="session")
def auth(backend) -> dict[str, str]:
    _, headers = register_and_login(backend["base_url"])
    return headers


@pytest.fixture(scope="session")
def seeded(backend, auth) -> dict:
    """造一个 200 条均衡样本的仓库，并通过 API 训练一个 logistic 模型。"""
    from app.models.commit import Commit
    from app.models.feature_vector import FeatureVector
    from app.models.repository import Repository

    base_url = backend["base_url"]
    owner_id = current_user_id(base_url, auth)
    Session = db_factory(backend["db_path"])
    with Session() as session:
        repository = Repository(
            url="https://github.com/integration/seeded-repo",
            status="DONE",
            max_commits=200,
            owner_id=owner_id,
        )
        session.add(repository)
        session.flush()
        base_time = datetime(2025, 1, 1)
        for index in range(200):
            commit = Commit(
                repository_id=repository.id,
                commit_hash=f"{30000 + index:040x}",
                author=f"dev{index % 5}",
                committed_at=base_time + timedelta(hours=index),
                is_defect_introducing=index % 2 == 0,
            )
            session.add(commit)
            session.flush()
            session.add(
                FeatureVector(
                    commit_id=commit.id,
                    f1_ns=index % 5,
                    f2_nd=index % 3,
                    f3_nf=index % 4,
                    f4_entropy=0.1 + (index % 9) / 10,
                    f5_la=index % 8,
                    f6_ld=index % 6,
                    f7_lt=index * 2,
                    f8_fix=index % 2 == 0,
                    f9_ndev=index % 5,
                    f10_age=float(index % 20),
                    f11_sexp=0.1 + (index % 7) / 20,
                    f12_rexp=0.05 + (index % 4) / 20,
                    f13_exp=0.3 + (index % 6) / 10,
                    f14_nuc=index % 4,
                )
            )
        session.commit()
        repository_id = repository.id

    response = requests.post(
        f"{base_url}/api/v1/repositories/{repository_id}/train",
        json={"models": ["logistic"], "train_ratio": 0.8},
        headers=auth,
        timeout=10,
    )
    response.raise_for_status()
    batch_id = response.json()["data"]["batch_id"]

    batch: dict = {}
    deadline = datetime.now().timestamp() + 120
    while datetime.now().timestamp() < deadline:
        batch = requests.get(
            f"{base_url}/api/v1/training-batches/{batch_id}", headers=auth, timeout=10
        ).json()["data"]
        if batch["status"] not in {"PENDING", "RUNNING"}:
            break
        import time

        time.sleep(0.5)
    assert batch.get("status") == "DONE", batch
    model_id = batch["models"][0]["model_run_id"]

    prediction = requests.post(
        f"{base_url}/api/v1/predictions/run",
        json={"model_run_id": model_id, "repository_id": repository_id},
        headers=auth,
        timeout=30,
    )
    prediction.raise_for_status()

    return {
        "repository_id": repository_id,
        "model_id": model_id,
        "batch_id": batch_id,
        "predicted": prediction.json()["data"]["predicted"],
    }


@pytest.fixture(scope="session")
def other_user(backend) -> dict[str, str]:
    _, headers = register_and_login(backend["base_url"])
    return headers



# ==== api 套件用到的常量 ====
import os
import time
import uuid

BASE_URL = os.environ.get("IT_BASE_URL", "http://127.0.0.1:8000")
API_PREFIX = "/api/v1"
DEFAULT_TIMEOUT = float(os.environ.get("IT_TIMEOUT", "60"))


# ==== 以下为 api 套件（韦东川）的 fixture ====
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
    """挑一个已完成分析、有提交且有预测结果的仓库，作为只读样本。

    预测/解释/风险类用例都依赖预测结果；仅按 status=DONE + commits>0
    选仓库会选到未生成预测的仓库（租户隔离后尤其明显），导致大量 409。
    """
    response = client.get("/repositories", params={"page": 1, "size": 50})
    assert response.status_code == 200, response.text
    items = envelope(response)["items"]
    candidates = [
        item
        for item in items
        if item.get("status") == "DONE" and int(item.get("commits") or 0) > 0
    ]
    with_prediction: list[tuple[int, int, dict]] = []
    fallback: list[dict] = []
    for item in candidates:
        predict = client.get(
            f"/repositories/{item['id']}/predictions", params={"page": 1, "size": 1}
        )
        if predict.status_code != 200:
            continue
        data = predict.json().get("data") or {}
        if not data.get("items"):
            continue
        fallback.append(item)
        stats = client.get(
            f"/repositories/{item['id']}/sample-stats", params={"feature_set": "kamei14"}
        )
        labeled = 0
        if stats.status_code == 200:
            labeled = int((stats.json().get("data") or {}).get("labeled") or 0)
        models_response = client.get(
            "/models",
            params={"repository_id": item["id"], "scope": "repo", "size": 1},
        )
        repo_models = 0
        if models_response.status_code == 200:
            repo_models = int(
                ((models_response.json().get("data") or {}).get("total")) or 0
            )
        with_prediction.append((int(repo_models > 0), labeled, item))
    if with_prediction:
        # 优先选已训练过仓库模型的仓库：说明它的样本可训练且分层正例足够，
        # 避免选到「有大量标注但时间切分尾部正例不足」的仓库导致训练用例 422。
        trained = [pair for pair in with_prediction if pair[0] == 1]
        pool = trained or with_prediction
        return max(pool, key=lambda pair: pair[1])[2]
    pytest.skip("当前库中没有已完成且有预测结果的仓库，依赖真实数据的用例跳过")


@pytest.fixture(scope="session")
def sample_commit(client: ApiClient, done_repo: dict) -> dict:
    """取一条带预测的提交，供提交详情 / 解释类用例使用。"""
    response = client.get(
        f"/repositories/{done_repo['id']}/predictions", params={"page": 1, "size": 1}
    )
    assert response.status_code == 200, response.text
    data = envelope(response)
    items = data["items"]
    if not items:
        pytest.skip("该仓库尚无预测结果，跳过依赖预测数据的用例")
    item = dict(items[0])
    item.setdefault("model_run_id", data.get("model_run_id"))
    return item


@pytest.fixture(scope="session")
def kamei_model_id(client: ApiClient, done_repo: dict) -> int:
    """取一个 Kamei 14 维仓库模型，供只支持 14 维特征的 CSV 预测用例使用。"""
    response = client.get(
        "/models",
        params={
            "repository_id": done_repo["id"],
            "scope": "repo",
            "feature_set": "kamei14",
            "size": 50,
        },
    )
    assert response.status_code == 200, response.text
    items = envelope(response)["items"]
    if not items:
        pytest.skip("当前仓库没有 Kamei 14 维模型，跳过 CSV 预测用例")
    return int(items[0]["id"])


@pytest.fixture()
def temp_repo(client: ApiClient):
    """按需创建临时仓库并在用例结束后删除，保证不残留数据。"""
    created_ids: list[int] = []

    def factory(url: str = "https://github.com/it-fixture/not-a-repo.git", **overrides):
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
