"""B5 CSV 上传与样本查询接口测试。"""

from __future__ import annotations

import io

from openpyxl import Workbook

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


def test_upload_xlsx_uses_same_quality_pipeline(client) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["commit_hash", "is_defect_introducing"])
    sheet.append(["a" * 40, True])
    sheet.append(["b" * 40, False])
    buffer = io.BytesIO()
    workbook.save(buffer)

    response = client.post(
        "/api/v1/datasets/upload",
        params={"name": "demo.xlsx", "source": "本地 Excel", "format": "xlsx"},
        content=buffer.getvalue(),
        headers={
            "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        },
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["dataset"]["sample_count"] == 2
    assert data["quality"]["valid"] == 2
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
