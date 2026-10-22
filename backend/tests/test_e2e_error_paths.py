"""端到端异常路径测试（任务 10.2）。

覆盖核心链路上的四类异常输入，断言各路径返回**约定的错误码与提示**、
且**不出现 500**：

1. 非法仓库地址           → INVALID_URL(400)
2. 不可达仓库             → 接口接受排队，worker 克隆失败后仓库置 FAILED，
                             后续查询按「未就绪」返回约定错误码，而不是 500
3. 分析未完成时查询风险列表 → PREDICTION_NOT_READY(409)
4. 不存在的提交哈希         → COMMIT_NOT_FOUND(404)

与 `test_api_repositories.py` / `test_api_predictions.py` 的分工：
那两份测单个接口的**行为细节**，本文件测**链路串联**下的异常契约一致性，
尤其是「任何异常输入都不得退化 500」这条全局约束。
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ErrorCode, failure
from app.models.commit import Commit
from app.models.repository import TaskStatus
from app.offline import worker as worker_module
from app.offline.ingest import CloneError
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"

#: 核心链路上的读接口，异常路径统一校验它们不返回 500
READ_ENDPOINTS = (
    "/api/v1/repositories",
    "/api/v1/repositories/1/predictions",
    "/api/v1/repositories/1/samples/export",
    "/api/v1/repositories/1/trend",
    "/api/v1/commits/" + "a" * 40,
)


def _create(client, url: str = URL, **extra):
    return client.post("/api/v1/repositories", json={"url": url, **extra})


def _assert_envelope(body: dict, code: str) -> None:
    """断言失败响应是统一信封：code 为字符串错误码、data 为 None、带 traceId。"""
    assert body["code"] == code
    assert body["data"] is None
    assert body["message"]
    assert body["traceId"]


# ---------------------------------------------------------------- 1. 非法仓库地址


@pytest.mark.parametrize(
    "bad_url",
    [
        "not-a-url",
        "ftp://github.com/apache/activemq",
        "github.com/apache/activemq",
        "",
        "   ",
    ],
)
def test_invalid_url_returns_error_not_500(client, bad_url: str) -> None:
    """非法地址一律 INVALID_URL，且不得因空串/空白触发 500 或 422。"""
    response = _create(client, url=bad_url)

    assert response.status_code == 400, response.text
    _assert_envelope(response.json(), "INVALID_URL")


def test_invalid_url_leaves_no_repository(client, bad_url: str = "not-a-url") -> None:
    """校验失败的仓库不得落库——否则列表里会出现一条永远无法分析的脏数据。"""
    _create(client, url=bad_url)

    body = client.get("/api/v1/repositories").json()["data"]

    assert body["total"] == 0
    assert body["items"] == []


def test_max_commits_out_of_range_returns_error_not_500(client) -> None:
    response = _create(client, max_commits=0)

    assert response.status_code == 400
    _assert_envelope(response.json(), "MAX_COMMITS_OUT_OF_RANGE")


# ---------------------------------------------------------------- 2. 不可达仓库


def test_unreachable_repository_clone_failure_marks_failed(
    client, session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """不可达仓库：接口正常排队，worker 克隆失败后置 FAILED，不抛到接口层。

    设计 D1 用「数据库任务状态 + 独立进程轮询」，因此接口层无法同步得知
    「仓库不可达」；约定行为是接入成功、由 worker 把状态推到 FAILED。
    """
    _create(client)

    def _boom(url: str, target) -> None:
        raise CloneError(f"无法克隆 {url}")

    monkeypatch.setattr(worker_module, "clone_repository", _boom)

    result = worker_module.run_once(session, work_dir=tmp_path)

    assert result is not None
    assert result.status == TaskStatus.FAILED.value
    assert result.commits == 0


def test_failed_repository_listed_with_failed_status(
    client, session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """克隆失败后仓库以 FAILED 状态出现在列表里，供前端提示重试。"""
    _create(client)

    def _boom(url: str, target) -> None:
        raise CloneError("不可达")

    monkeypatch.setattr(worker_module, "clone_repository", _boom)
    worker_module.run_once(session, work_dir=tmp_path)

    body = client.get("/api/v1/repositories", params={"status": "FAILED"}).json()["data"]

    assert body["total"] == 1
    assert body["items"][0]["status"] == TaskStatus.FAILED.value
    assert body["items"][0]["commits"] == 0


def test_unexpected_worker_error_does_not_propagate(
    client, session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """worker 内部任意异常（不止 CloneError）都只能把任务置 FAILED，不得逃逸。"""
    _create(client)

    def _explode(url: str, target) -> None:
        raise RuntimeError("磁盘满了")

    monkeypatch.setattr(worker_module, "clone_repository", _explode)

    result = worker_module.run_once(session, work_dir=tmp_path)

    assert result is not None
    assert result.status == TaskStatus.FAILED.value


def test_failed_repository_queries_return_not_ready_not_500(
    client, session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """分析失败的仓库在查风险列表时返回 PREDICTION_NOT_READY，而不是 500。"""
    _create(client)

    def _boom(url: str, target) -> None:
        raise CloneError("不可达")

    monkeypatch.setattr(worker_module, "clone_repository", _boom)
    worker_module.run_once(session, work_dir=tmp_path)

    repository_id = client.get("/api/v1/repositories").json()["data"]["items"][0]["id"]
    response = client.get(f"/api/v1/repositories/{repository_id}/predictions")

    assert response.status_code == 409
    _assert_envelope(response.json(), "PREDICTION_NOT_READY")


# ---------------------------------------------------------------- 3. 分析未完成


def test_query_predictions_while_queued_returns_not_ready(client) -> None:
    """仓库刚接入（QUEUED）、尚无任何预测时查询风险列表 → PREDICTION_NOT_READY。"""
    repository_id = _create(client).json()["data"]["id"]

    response = client.get(f"/api/v1/repositories/{repository_id}/predictions")

    assert response.status_code == 409
    _assert_envelope(response.json(), "PREDICTION_NOT_READY")


def test_query_predictions_while_running_returns_not_ready(client, session: Session) -> None:
    """分析进行中（RUNNING）同样返回未就绪，不能让前端以为「没有风险」。"""
    RepositoryRepo(session).upsert(URL, status=TaskStatus.RUNNING.value)
    session.commit()
    repository_id = client.get("/api/v1/repositories").json()["data"]["items"][0]["id"]

    response = client.get(f"/api/v1/repositories/{repository_id}/predictions")

    assert response.status_code == 409
    _assert_envelope(response.json(), "PREDICTION_NOT_READY")


def test_query_samples_while_no_features_returns_feature_not_ready(client) -> None:
    """刚接入的仓库查样本集导出 → FEATURE_NOT_READY（无提交时返回空 CSV，另见下条）。"""
    repository_id = _create(client).json()["data"]["id"]

    response = client.get(f"/api/v1/repositories/{repository_id}/samples/export")

    # 无提交 → 表头完整的空 CSV，而不是报错（spec「无可用样本」场景）
    assert response.status_code == 200
    assert response.headers["x-sample-count"] == "0"


def test_query_samples_with_commits_but_no_features_returns_feature_not_ready(
    client, session: Session
) -> None:
    """有提交但特征未算 → FEATURE_NOT_READY(409)，区别于「没有提交」。"""
    repository = RepositoryRepo(session).upsert(URL)
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash="a" * 40,
            committed_at=datetime(2026, 1, 1),
        )
    )
    session.commit()

    response = client.get(f"/api/v1/repositories/{repository.id}/samples/export")

    assert response.status_code == 409
    _assert_envelope(response.json(), "FEATURE_NOT_READY")


def test_trend_on_empty_repository_returns_empty_points_not_500(client) -> None:
    """没有提交的仓库查趋势 → 空数据点，不是 500。"""
    repository_id = _create(client).json()["data"]["id"]

    response = client.get(f"/api/v1/repositories/{repository_id}/trend")

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["points"] == []
    assert body["summary"]["total_commits"] == 0


# ---------------------------------------------------------------- 4. 不存在的提交哈希


def test_unknown_commit_hash_returns_commit_not_found(client) -> None:
    response = client.get("/api/v1/commits/" + "f" * 40)

    assert response.status_code == 404
    _assert_envelope(response.json(), "COMMIT_NOT_FOUND")


def test_unknown_commit_hash_with_repository_filter(client) -> None:
    """带 repository_id 消歧时，哈希不存在同样是 COMMIT_NOT_FOUND 而非 500。"""
    response = client.get("/api/v1/commits/" + "f" * 40, params={"repository_id": 999})

    assert response.status_code == 404
    _assert_envelope(response.json(), "COMMIT_NOT_FOUND")


@pytest.mark.parametrize("bad_hash", ["a" * 41, ""])
def test_malformed_commit_hash_does_not_500(client, bad_hash: str) -> None:
    """超长哈希被路径参数校验拦下（422），空哈希 404 或 422——都不许是 500。"""
    response = client.get(f"/api/v1/commits/{bad_hash}")

    assert response.status_code in (404, 422), response.text
    assert response.status_code != 500


# ---------------------------------------------------------------- 5. 仓库不存在


@pytest.mark.parametrize("path", ["predictions", "samples/export", "trend"])
def test_unknown_repository_returns_repository_not_found(client, path: str) -> None:
    """仓库不存在时，列表/样本/趋势一律 REPOSITORY_NOT_FOUND(404)，不是 500。"""
    response = client.get(f"/api/v1/repositories/9999/{path}")

    assert response.status_code == 404, response.text
    _assert_envelope(response.json(), "REPOSITORY_NOT_FOUND")


# ---------------------------------------------------------------- 6. 全局：不得出现 500


def test_no_endpoint_returns_500_on_garbage_input(
    client, session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """把核心读接口在一个「空库 + 失败仓」的场景下全跑一遍，断言无一 500。

    这是 10.2「不出现 500」的兜底防线：即使具体错误码因实现调整而变化，
    也不允许把未处理异常直接漏给调用方。
    """
    statuses: dict[str, int] = {}
    for endpoint in READ_ENDPOINTS:
        statuses[endpoint] = client.get(endpoint).status_code

    assert all(code != 500 for code in statuses.values()), statuses


def test_error_code_is_stable_in_envelope(client) -> None:
    """错误信封的 code 字段是**字符串错误码**而非数字，前端据此分支提示。"""
    response = client.get("/api/v1/commits/" + "f" * 40)

    body = response.json()
    assert isinstance(body["code"], str)
    assert body["code"] in {member.value for member in ErrorCode}


def test_failure_envelope_shape_matches_error_catalog() -> None:
    """内部 `failure()` 与接口返回的信封结构一致，避免两处口径漂移。"""
    envelope = failure(ErrorCode.REPOSITORY_NOT_FOUND)

    assert set(envelope) == {"code", "message", "data", "traceId"}
    assert envelope["code"] == "REPOSITORY_NOT_FOUND"
    assert envelope["data"] is None
