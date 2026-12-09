"""B5 CSV 上传与样本查询接口测试。"""

from __future__ import annotations

from datetime import datetime

from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.services import dataset_upload

HEADER = "commit_hash,is_defect_introducing\n"


def _csv(rows: list[str]) -> str:
    return HEADER + "\n".join(rows) + "\n"


def _upload(client, text: str, *, name: str = "demo.csv"):
    return client.post(
        "/api/v1/datasets/upload",
        params={"name": name, "source": "本地 CSV"},
        content=text.encode("utf-8"),
        headers={"Content-Type": "text/csv"},
    )


def test_upload_100_rows_and_list_samples(client) -> None:
    rows = [f"{index:040x},{'true' if index % 2 == 0 else 'false'}" for index in range(100)]

    response = _upload(client, _csv(rows))

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["dataset"]["sample_count"] == 100
    assert data["dataset"]["label_scheme"] == "is_defect_introducing"
    assert data["quality"]["rows"] == 100
    assert data["quality"]["valid"] == 100
    assert data["quality"]["positives"] == 50
    assert "共 100 行" in data["quality"]["quality_note"]

    samples = client.get(
        f"/api/v1/datasets/{data['dataset']['id']}/samples", params={"page": 1, "size": 20}
    ).json()["data"]
    assert samples["total"] == 100
    assert len(samples["items"]) == 20


def test_upload_counts_invalid_and_duplicates(client) -> None:
    text = _csv(
        [
            f"{'a' * 40},true",
            f"{'a' * 40},false",  # 重复哈希
            "not-a-hash,true",  # 非法哈希
            f"{'b' * 40},maybe",  # 非法标签
        ]
    )

    data = _upload(client, text).json()["data"]

    assert data["quality"]["rows"] == 4
    assert data["quality"]["valid"] == 1
    assert data["quality"]["duplicates"] == 1
    assert data["quality"]["invalid"] == 2
    assert data["quality"]["positives"] == 1


def test_upload_missing_column_is_rejected(client) -> None:
    response = _upload(client, "commit_hash,label\n" + f"{'a' * 40},true\n")

    assert response.status_code == 400
    assert response.json()["code"] == "DATASET_UPLOAD_INVALID"


def test_upload_without_valid_rows_is_rejected(client) -> None:
    response = _upload(client, _csv(["bad-hash,maybe"]))

    assert response.status_code == 422
    assert response.json()["code"] == "DATASET_QUALITY_CHECK_FAILED"


def test_upload_accepts_bom_and_empty_labels(client) -> None:
    text = "\ufeff" + _csv([f"{'c' * 40},"])

    data = _upload(client, text).json()["data"]

    assert data["quality"]["valid"] == 1
    assert data["quality"]["positives"] == 0


def test_list_samples_returns_commit_time_and_features(client, session) -> None:
    """样本预览需要提交时间与 14 维特征；旧样本没有这两列时返回 null。"""
    dataset = Dataset(
        dataset_key="upload-features",
        name="带特征的样本",
        sample_count=2,
        label_scheme="is_defect_introducing",
    )
    session.add(dataset)
    session.flush()
    session.add_all(
        [
            DatasetSample(
                dataset_id=dataset.id,
                commit_hash="a" * 40,
                is_defect_introducing=True,
                committed_at=datetime(2026, 1, 2, 3, 4, 5),
                author="alice",
                features={"f1_ns": 3.0, "f5_la": 12.0},
            ),
            DatasetSample(
                dataset_id=dataset.id,
                commit_hash="b" * 40,
                is_defect_introducing=False,
            ),
        ]
    )
    session.commit()

    data = client.get(f"/api/v1/datasets/{dataset.id}/samples").json()["data"]

    assert data["total"] == 2
    first, second = data["items"]
    assert first["author"] == "alice"
    assert first["committed_at"].startswith("2026-01-02T03:04:05")
    assert first["features"] == {"f1_ns": 3.0, "f5_la": 12.0}
    assert second["author"] is None
    assert second["committed_at"] is None
    assert second["features"] is None


def test_upload_rejects_non_csv_extension(client) -> None:
    """带扩展名但不是 .csv 的上传直接拒绝（安全测试 SEC-004）。"""
    response = _upload(client, _csv([f"{'a' * 40},true"]), name="evil.exe")

    assert response.status_code == 400
    assert response.json()["code"] == "DATASET_UPLOAD_INVALID"
    assert ".csv" in response.json()["message"]


def test_upload_rejects_unsafe_dataset_name(client) -> None:
    """数据集名称含引号/分号等字符时拒绝（安全测试 SEC-003）。"""
    response = _upload(client, _csv([f"{'a' * 40},true"]), name="' OR 1=1.csv")

    assert response.status_code == 400
    assert response.json()["code"] == "DATASET_UPLOAD_INVALID"


def test_upload_reads_author_column(client) -> None:
    """CSV 带 author 列时样本预览可展示作者；没有该列则为 null。"""
    text = "commit_hash,is_defect_introducing,author\n" + f"{'d' * 40},true,Alice\n"

    data = _upload(client, text).json()["data"]
    samples = client.get(f"/api/v1/datasets/{data['dataset']['id']}/samples").json()["data"]

    assert samples["items"][0]["author"] == "Alice"


def test_list_samples_unknown_dataset(client) -> None:
    response = client.get("/api/v1/datasets/9999/samples")

    assert response.status_code == 404
    assert response.json()["code"] == "DATASET_NOT_FOUND"


def test_upload_rejects_oversized_file(client, monkeypatch) -> None:
    monkeypatch.setattr(dataset_upload, "MAX_UPLOAD_BYTES", 32)

    response = _upload(client, _csv([f"{'a' * 40},true"]))

    assert response.status_code == 400
    assert response.json()["code"] == "DATASET_UPLOAD_INVALID"
    assert "MB" in response.json()["message"]


def test_upload_rejects_too_many_rows(client, monkeypatch) -> None:
    monkeypatch.setattr(dataset_upload, "MAX_ROWS", 2)
    rows = [f"{index:040x},true" for index in range(3)]

    response = _upload(client, _csv(rows))

    assert response.status_code == 400
    assert response.json()["code"] == "DATASET_UPLOAD_INVALID"
    assert "行上限" in response.json()["message"]
