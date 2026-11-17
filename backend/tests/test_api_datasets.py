"""API-07 导入公开数据集测试（任务 7.8）。

覆盖成功导入与非法数据集标识。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.models.commit import Commit
from app.models.repository import Repository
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
    assert body["data"]["quality"]["rows"] == 2
    assert body["data"]["quality"]["valid"] == 2
    assert body["data"]["quality"]["positives"] == 1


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
    path.write_text("ident,value\nx,1\n", encoding="utf-8")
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


def test_list_available_datasets_reports_file_state(client, csv_dataset) -> None:
    response = client.get("/api/v1/datasets/available")

    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert items == [
        {
            "key": KEY,
            "name": "API 数据集",
            "source_url": "https://example.com/api.csv",
            "label_scheme": "binary",
            "file_name": "api.csv",
            "file_exists": True,
            "imported": False,
            "dataset_id": None,
        }
    ]


HASH_A = "a" * 40
HASH_B = "b" * 40


@pytest.fixture()
def matched_dataset(tmp_path: Path):
    """注册一个包含 40 位提交哈希的公开数据集。"""
    clear_registry()
    path = tmp_path / "public.csv"
    path.write_text(
        "\n".join(
            [
                "commit,is_buggy,defect_type",
                f"{HASH_A},1,空指针",
                f"{HASH_B},0,",
                f"{HASH_B},1,重复提交",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _register(path, KEY)
    yield
    clear_registry()


def test_import_persists_samples_and_exposes_quality(client, matched_dataset) -> None:
    response = client.post("/api/v1/datasets/import", json={"dataset_key": KEY})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sample_count"] == 2
    assert data["quality"] == {
        "rows": 3,
        "valid": 2,
        "invalid": 0,
        "duplicates": 1,
        "positives": 1,
        "quality_note": data["quality"]["quality_note"],
    }

    dataset_id = client.get("/api/v1/datasets").json()["data"]["items"][0]["id"]
    samples = client.get(f"/api/v1/datasets/{dataset_id}/samples?page=1&size=10").json()["data"]
    assert samples["total"] == 2
    assert samples["stats"]["labeled"] == 2
    assert samples["stats"]["positives"] == 1
    assert samples["stats"]["defect_types"] == {"空指针": 1}
    assert samples["items"][0]["defect_type"] == "空指针"

    stats = client.get(f"/api/v1/datasets/{dataset_id}/stats").json()["data"]
    assert stats["total"] == 2
    assert stats["projects"] == {"未标注项目": {"total": 2, "positives": 1}}


def test_dataset_match_reports_commit_overlap(client, session, matched_dataset) -> None:
    client.post("/api/v1/datasets/import", json={"dataset_key": KEY})
    dataset_id = client.get("/api/v1/datasets").json()["data"]["items"][0]["id"]

    repository = Repository(url="https://github.com/apache/demo", status="DONE")
    session.add(repository)
    session.flush()
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash=HASH_A,
            committed_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    session.commit()

    response = client.get(f"/api/v1/datasets/{dataset_id}/match?repository_id={repository.id}")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "total": 2,
        "matched": 1,
        "unmatched": 1,
        "matched_positives": 1,
    }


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
