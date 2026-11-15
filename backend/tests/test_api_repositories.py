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
    assert body["data"]["sequence_no"] == 1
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
    assert second.json()["data"]["sequence_no"] == first["sequence_no"]
    assert second.json()["data"]["max_commits"] == 800
    # 列表里仍只有一条
    assert client.get("/api/v1/repositories").json()["data"]["total"] == 1


def test_repository_sequence_numbers_are_independent_of_primary_keys(client) -> None:
    numbers = []
    for url in (URL, URL_B, "https://github.com/apache/hadoop"):
        numbers.append(_create(client, url=url).json()["data"]["sequence_no"])

    assert numbers == [1, 2, 3]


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


def test_list_repositories_includes_high_risk_commit_count(client, session) -> None:
    """API-02 返回各仓库的高风险提交数（任务 7.9）。"""
    from datetime import datetime

    from app.models.commit import Commit
    from app.models.model_run import ModelRun
    from app.models.prediction import Prediction
    from app.repositories import CommitRepo, RepositoryRepo

    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    model_run = ModelRun(
        name="logistic_regression",
        model_type="classic_ml",
        auc=0.81,
        is_active=True,
    )
    session.add(model_run)
    session.commit()

    commit_repo = CommitRepo(session)
    levels = ["HIGH", "HIGH", "LOW"]
    commit_ids: list[int] = []
    for index in range(len(levels)):
        commit = commit_repo.upsert(
            Commit(
                repository_id=repository.id,
                commit_hash=f"{index:040d}",
                author="tester",
                committed_at=datetime(2026, 1, index + 1),
            )
        )
        commit_ids.append(commit.id)
    session.commit()

    for commit_id, level in zip(commit_ids, levels, strict=True):
        session.add(
            Prediction(
                commit_id=commit_id,
                model_run_id=model_run.id,
                risk_probability=0.9 if level == "HIGH" else 0.1,
                risk_level=level,
            )
        )
    session.commit()

    body = client.get("/api/v1/repositories").json()["data"]
    item = next(row for row in body["items"] if row["url"] == URL)

    assert item["commits"] == 3
    assert item["high_risk_commits"] == 2


def test_list_repositories_high_risk_is_zero_without_predictions(client) -> None:
    """尚无预测结果时 high_risk_commits 为 0，不把未预测误算成低风险。"""
    _create(client)

    body = client.get("/api/v1/repositories").json()["data"]

    assert body["items"][0]["high_risk_commits"] == 0
