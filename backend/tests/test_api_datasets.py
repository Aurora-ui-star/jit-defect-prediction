"""API-07 导入公开数据集测试（任务 7.8）。

覆盖成功导入与非法数据集标识。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select

from app.models.dataset import Dataset
from app.models.user import User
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


def _seed_many_datasets(session, count: int = 20) -> None:
    user = session.scalar(select(User).where(User.username == "tester"))
    assert user is not None
    for index in range(count):
        session.add(Dataset(dataset_key=f"quota-{index}", name=f"配额 {index}", owner_id=user.id))
    session.commit()


def test_upload_dataset_not_limited_by_existing_count(client, session) -> None:
    """已有 20 个数据集时仍可上传第 21 个。"""
    _seed_many_datasets(session)

    response = client.post(
        "/api/v1/datasets/upload?name=extra",
        content="commit_hash,is_defect_introducing\n" + "a" * 40 + ",1\n",
        headers={"Content-Type": "text/csv"},
    )

    assert response.status_code == 201, response.text


def test_import_dataset_not_limited_by_existing_count(client, session, csv_dataset) -> None:
    """已有 20 个数据集时仍可导入第 21 个。"""
    _seed_many_datasets(session)

    response = client.post("/api/v1/datasets/import", json={"dataset_key": KEY})

    assert response.status_code == 200, response.text
