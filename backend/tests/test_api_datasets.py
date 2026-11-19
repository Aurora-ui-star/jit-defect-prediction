"""API-07 导入公开数据集测试（任务 7.8）。

覆盖成功导入与非法数据集标识。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.offline import DatasetSpec, clear_registry, register_csv_dataset

KEY = "kamei2013_api"


def _register(path: Path, key: str) -> None:
    register_csv_dataset(
        DatasetSpec(
            key=key,
            name="API 数据集",
            source_url="https://example.com/api.csv",
            label_scheme="binary",
            data_path=path,
        )
    )


@pytest.fixture()
def csv_dataset(tmp_path: Path):
    clear_registry()
    path = tmp_path / "api.csv"
    path.write_text("commit_hash,is_buggy\naaa,1\nbbb,0\n", encoding="utf-8")
    _register(path, KEY)
    yield
    clear_registry()


def test_import_dataset_endpoint_success(client, csv_dataset) -> None:
    response = client.post("/api/v1/datasets/import", json={"dataset_key": KEY})

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["dataset_key"] == KEY
    assert body["data"]["sample_count"] == 2
    assert body["data"]["label_scheme"] == "binary"
    assert body["data"]["imported_at"]


def test_import_dataset_endpoint_unknown_key(client, csv_dataset) -> None:
    response = client.post("/api/v1/datasets/import", json={"dataset_key": "not_registered"})

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "DATASET_NOT_FOUND"
    assert body["data"] is None


def test_import_dataset_endpoint_duplicate(client, csv_dataset) -> None:
    client.post("/api/v1/datasets/import", json={"dataset_key": KEY})

    response = client.post("/api/v1/datasets/import", json={"dataset_key": KEY})

    assert response.status_code == 409
    assert response.json()["code"] == "DATASET_ALREADY_IMPORTED"


def test_import_dataset_endpoint_quality_failure(client, tmp_path: Path) -> None:
    clear_registry()
    path = tmp_path / "bad.csv"
    path.write_text("sha,label\nx,1\n", encoding="utf-8")
    _register(path, "bad")

    response = client.post("/api/v1/datasets/import", json={"dataset_key": "bad"})

    assert response.status_code == 422
    assert response.json()["code"] == "DATASET_QUALITY_CHECK_FAILED"
    clear_registry()


def test_list_datasets_empty(client) -> None:
    """空库返回空列表而不是错误：训练页据此区分「还没上传」与「接口坏了」。"""
    response = client.get("/api/v1/datasets")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["data"] == {"total": 0, "items": []}


def test_list_datasets_returns_uploaded_metadata(client) -> None:
    csv_body = "commit_hash,is_defect_introducing\n" + "".join(
        f"{index:040x},1\n" for index in range(1, 4)
    )
    client.post(
        "/api/v1/datasets/upload?name=my-labels",
        content=csv_body,
        headers={"Content-Type": "text/csv"},
    )

    response = client.get("/api/v1/datasets")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1
    item = data["items"][0]
    assert item["name"] == "my-labels"
    assert item["sample_count"] == 3
    assert item["id"] >= 1
    assert item["imported_at"]


def test_list_datasets_orders_newest_first(client) -> None:
    for index, name in enumerate(("first", "second"), start=1):
        csv_body = f"commit_hash,is_defect_introducing\n{index:040x},1\n"
        client.post(
            f"/api/v1/datasets/upload?name={name}",
            content=csv_body,
            headers={"Content-Type": "text/csv"},
        )

    items = client.get("/api/v1/datasets").json()["data"]["items"]

    assert [item["name"] for item in items] == ["second", "first"]


def test_dataset_analytics_endpoints(client) -> None:
    """数据集分析：统计、样本、按年标签、特征分布与导出。"""
    content = (
        "commit_hash,is_buggy,commitdate,NS,NF\n"
        "aaa,1,2020/01/02 03:04,3,5\n"
        "bbb,0,2021/02/03 04:05,1,2\n"
    )
    upload = client.post(
        "/api/v1/datasets/upload?name=分析集",
        content=content,
        headers={"content-type": "text/csv"},
    )
    dataset_id = upload.json()["data"]["dataset"]["id"]

    stats = client.get(f"/api/v1/datasets/{dataset_id}/sample-stats").json()["data"]
    assert stats["total"] == 2
    assert stats["labeled"] == 2
    assert stats["defects"] == 1
    assert stats["positive_rate"] == 0.5

    samples = client.get(
        f"/api/v1/datasets/{dataset_id}/samples?page=1&size=10&labeled_only=true"
    ).json()["data"]
    assert samples["total"] == 2
    assert samples["items"][0]["label"] is True
    assert samples["items"][0]["features"]

    labels = client.get(f"/api/v1/datasets/{dataset_id}/label-stats").json()["data"]
    assert [bucket["period"] for bucket in labels["buckets"]] == ["2020", "2021"]

    distribution = client.get(
        f"/api/v1/datasets/{dataset_id}/feature-distribution?feature=NS&bins=5"
    ).json()["data"]
    assert distribution["available"] is True
    assert distribution["total"] == 2

    export = client.get(f"/api/v1/datasets/{dataset_id}/samples/export")
    assert export.status_code == 200
    assert "commit_hash" in export.text
    assert "aaa" in export.text
