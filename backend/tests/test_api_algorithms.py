"""B10 算法清单接口测试。"""

from __future__ import annotations

from app.models.model_run import ModelType


def test_algorithms_returns_eight_models(client) -> None:
    data = client.get("/api/v1/algorithms").json()["data"]

    assert data["total"] == 8
    assert {item["key"] for item in data["algorithms"]} == {model.value for model in ModelType}


def test_algorithms_categories_and_params(client) -> None:
    algorithms = client.get("/api/v1/algorithms").json()["data"]["algorithms"]

    categories = [item["category"] for item in algorithms]
    assert categories.count("classic") == 4
    assert categories.count("deep") == 4

    for item in algorithms:
        assert item["name"]
        assert item["description"]
        assert item["params"], f"{item['key']} 缺少可调参数"
        for param in item["params"]:
            assert {"name", "type", "default", "min", "max"} <= set(param)


def test_algorithms_requires_login(anon_client) -> None:
    response = anon_client.get("/api/v1/algorithms")

    assert response.status_code == 401
