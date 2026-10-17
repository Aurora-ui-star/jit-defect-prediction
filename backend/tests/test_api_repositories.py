"""API-01 创建仓库分析任务 / API-02 查询仓库列表测试（任务 7.1 / 7.2）。

覆盖 201、全部 4xx 错误码、分页与按状态过滤。
"""

from __future__ import annotations

URL = "https://github.com/apache/activemq"
URL_B = "https://github.com/apache/lucene"


def _create(client, url: str = URL, **extra):
    return client.post("/api/v1/repositories", json={"url": url, **extra})


def test_create_repository_returns_201(client) -> None:
    response = _create(client, max_commits=500)

    assert response.status_code == 201
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["url"] == URL
    assert body["data"]["status"] == "QUEUED"
    assert body["data"]["max_commits"] == 500
    assert body["data"]["id"] is not None
    assert body["traceId"]


def test_create_repository_envelope_shape(client) -> None:
    body = _create(client).json()

    assert set(body) == {"code", "message", "data", "traceId"}
    assert body["message"] == "ok"


def test_create_repository_invalid_url(client) -> None:
    response = _create(client, url="not-a-url")

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_URL"
    assert response.json()["data"] is None


def test_create_repository_max_commits_out_of_range(client) -> None:
    response = _create(client, max_commits=99)

    assert response.status_code == 400
    assert response.json()["code"] == "MAX_COMMITS_OUT_OF_RANGE"


def test_create_repository_duplicate_reuses_row(client) -> None:
    first = _create(client).json()["data"]
    second = _create(client, max_commits=800)

    assert second.status_code == 201
    assert second.json()["data"]["id"] == first["id"]
    assert second.json()["data"]["max_commits"] == 800
    # 列表里仍只有一条
    assert client.get("/api/v1/repositories").json()["data"]["total"] == 1


def test_create_repository_rejects_when_running(client, session) -> None:
    from app.models.repository import TaskStatus
    from app.repositories import RepositoryRepo

    RepositoryRepo(session).upsert(URL, status=TaskStatus.RUNNING.value)
    session.commit()

    response = _create(client)

    assert response.status_code == 409
    assert response.json()["code"] == "REPO_ALREADY_ANALYZING"


def test_list_repositories_pagination(client) -> None:
    for url in (URL, URL_B, "https://github.com/apache/hadoop"):
        _create(client, url=url)

    body = client.get("/api/v1/repositories", params={"page": 1, "size": 2}).json()["data"]

    assert body["total"] == 3
    assert body["page"] == 1
    assert body["size"] == 2
    assert len(body["items"]) == 2


def test_list_repositories_filter_by_status(client) -> None:
    _create(client)

    done = client.get("/api/v1/repositories", params={"status": "DONE"}).json()["data"]
    queued = client.get("/api/v1/repositories", params={"status": "QUEUED"}).json()["data"]

    assert done["total"] == 0
    assert done["items"] == []
    assert queued["total"] == 1


def test_list_repositories_page_beyond_total_is_empty(client) -> None:
    _create(client)

    body = client.get("/api/v1/repositories", params={"page": 5, "size": 20}).json()["data"]

    assert body["items"] == []
    assert body["total"] == 1
