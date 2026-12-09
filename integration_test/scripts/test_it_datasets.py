"""IT-097~IT-116 公开数据集端点（清单 / 导入 / 上传 / 删除 / 样本查询）。

# === AI 辅助说明 ===
# 本文件共 20 条测试用例
# [AI生成]：15 条
# [AI生成-人工修改]：5 条（上传契约（原始 text/csv 体）、导入幂等语义由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_datasets_01.docx
"""

from __future__ import annotations

import uuid

import pytest

from conftest import api_error, envelope, validation_error

FEATURES = [
    "NS", "ND", "NF", "Entropy", "LA", "LD", "LT", "FIX", "NDEV", "AGE", "SEXP", "REXP", "EXP", "NUC",
]


def _dataset_csv(rows: int = 2, labeled: bool = True) -> bytes:
    header = "commit_hash," + ("is_buggy," if labeled else "") + ",".join(FEATURES)
    lines = [header]
    for index in range(rows):
        commit = f"{index:040x}"
        label = "1" if index % 2 == 0 else "0"
        values = ",".join(str(index + 1) for _ in FEATURES)
        lines.append(f"{commit},{label + ',' if labeled else ''}{values}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _upload(client, name: str, content: bytes):
    """按真实契约上传：原始 text/csv 请求体（不是 multipart）。"""
    return client.post(
        "/datasets/upload",
        params={"name": name},
        data=content,
        headers={"Content-Type": "text/csv"},
    )


# 1) 数据集清单 -----------------------------------------------------------
def test_it_097_datasets_list_normal(client):
    """IT-097 数据集清单：返回总数与数据项，字段类型正确。[AI生成]"""
    response = client.get("/datasets")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"total", "items"}, f"字段不足：{sorted(data)}"
    assert data["total"] == len(data["items"]) >= 1, "测试库应至少有 1 个数据集"

    for item in data["items"]:
        required = {"id", "dataset_key", "name", "sample_count"}
        assert required <= set(item), f"数据项字段不足：{sorted(item)}"
        assert isinstance(item["id"], int) and item["id"] > 0
        assert isinstance(item["name"], str) and item["name"].strip()
        assert int(item["sample_count"]) >= 0


def test_it_098_datasets_list_missing_auth(anon):
    """IT-098 数据集清单：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/datasets"), 401, "UNAUTHORIZED")


def test_it_099_datasets_list_forged_token(anon):
    """IT-099 数据集清单：伪造令牌返回 401。[AI生成]"""
    api_error(anon.get("/datasets", headers={"Authorization": "Bearer x.y.z"}), 401, "UNAUTHORIZED")


def test_it_100_datasets_list_boundary_ordering_stable(client):
    """IT-100 数据集清单（边界）：连续两次读取返回的 id 顺序一致。[AI生成]"""
    first = [item["id"] for item in envelope(client.get("/datasets"))["items"]]
    second = [item["id"] for item in envelope(client.get("/datasets"))["items"]]
    assert first == second, "数据集清单顺序应稳定"


# 2) 导入公开数据集 -------------------------------------------------------
def test_it_101_datasets_import_existing_is_idempotent(client):
    """IT-101 导入数据集：重复导入同一 dataset_key 返回 409，且提示可直接复用。[AI生成-人工修改]"""
    existing = envelope(client.get("/datasets"))["items"][0]

    response = client.post("/datasets/import", json={"dataset_key": existing["dataset_key"]})

    api_error(response, 409, "DATASET_ALREADY_IMPORTED")
    assert str(existing["sample_count"]) in response.json()["message"], (
        "冲突提示应包含已有样本数，便于判断是否复用"
    )


def test_it_102_datasets_import_missing_auth(anon):
    """IT-102 导入数据集：不携带令牌返回 401。[AI生成]"""
    api_error(anon.post("/datasets/import", json={"dataset_key": "kamei2013_jit"}), 401, "UNAUTHORIZED")


def test_it_103_datasets_import_unknown_key(client):
    """IT-103 导入数据集：未注册的 dataset_key 返回 404 DATASET_NOT_FOUND。[AI生成]"""
    api_error(
        client.post("/datasets/import", json={"dataset_key": f"unknown_{uuid.uuid4().hex[:8]}"}),
        404,
        "DATASET_NOT_FOUND",
    )


def test_it_104_datasets_import_boundary_missing_key(client):
    """IT-104 导入数据集（边界）：缺少 dataset_key 返回 422。[AI生成]"""
    validation_error(client.post("/datasets/import", json={}))


# 3) 上传数据集 -----------------------------------------------------------
def test_it_105_datasets_upload_normal(client):
    """IT-105 上传数据集：原始 CSV 入库，返回数据集与质量报告。[AI生成-人工修改]"""
    name = f"it_upload_{uuid.uuid4().hex[:8]}"
    response = _upload(client, name, _dataset_csv(rows=3))

    assert response.status_code == 201, response.text
    data = envelope(response)
    assert set(data) >= {"dataset", "quality"}, f"字段不足：{sorted(data)}"
    dataset = data["dataset"]
    assert dataset["name"] == name
    assert int(dataset["sample_count"]) == 3
    quality = data["quality"]
    assert set(quality) >= {"rows", "valid", "invalid", "duplicates", "positives"}, (
        f"质量报告字段不足：{sorted(quality)}"
    )
    assert quality["rows"] == 3 and quality["valid"] == 3

    client.delete(f"/datasets/{dataset['id']}")


def test_it_106_datasets_upload_missing_auth(anon):
    """IT-106 上传数据集：不携带令牌返回 401。[AI生成]"""
    api_error(_upload(anon, f"it_{uuid.uuid4().hex[:6]}", _dataset_csv(rows=1)), 401, "UNAUTHORIZED")


def test_it_107_datasets_upload_invalid_csv(client):
    """IT-107 上传数据集：缺少提交标识列返回 400 DATASET_UPLOAD_INVALID。[AI生成]"""
    response = _upload(client, f"it_bad_{uuid.uuid4().hex[:6]}", b"x,y\n1,2\n")
    api_error(response, 400, "DATASET_UPLOAD_INVALID")


def test_it_108_datasets_upload_boundary_missing_name(client):
    """IT-108 上传数据集（边界）：缺少 name 查询参数返回 422；空体返回 400。[AI生成]"""
    validation_error(
        client.post("/datasets/upload", data=_dataset_csv(rows=1), headers={"Content-Type": "text/csv"})
    )
    empty = _upload(client, f"it_empty_{uuid.uuid4().hex[:6]}", b"")
    api_error(empty, 400, "DATASET_UPLOAD_INVALID")


# 4) 删除数据集 -----------------------------------------------------------
def test_it_109_datasets_delete_normal(client):
    """IT-109 删除数据集：上传后删除成功，再查询返回 404，形成闭环。[AI生成]"""
    created = _upload(client, f"it_del_{uuid.uuid4().hex[:6]}", _dataset_csv(rows=2))
    assert created.status_code == 201, created.text
    dataset_id = envelope(created)["dataset"]["id"]

    removed = client.delete(f"/datasets/{dataset_id}")
    assert removed.status_code == 200, removed.text
    envelope(removed)

    api_error(client.get(f"/datasets/{dataset_id}/samples"), 404, "DATASET_NOT_FOUND")


def test_it_110_datasets_delete_missing_auth(anon):
    """IT-110 删除数据集：不携带令牌返回 401。[AI生成]"""
    api_error(anon.delete("/datasets/1"), 401, "UNAUTHORIZED")


def test_it_111_datasets_delete_invalid_id(client):
    """IT-111 删除数据集：非整数 id 返回 422。[AI生成]"""
    validation_error(client.delete("/datasets/abc"))


def test_it_112_datasets_delete_boundary_twice(client):
    """IT-112 删除数据集（边界）：重复删除返回 404。[AI生成]"""
    created = _upload(client, f"it_del2_{uuid.uuid4().hex[:6]}", _dataset_csv(rows=1))
    dataset_id = envelope(created)["dataset"]["id"]
    assert client.delete(f"/datasets/{dataset_id}").status_code == 200
    api_error(client.delete(f"/datasets/{dataset_id}"), 404, "DATASET_NOT_FOUND")


# 5) 数据集样本 -----------------------------------------------------------
def test_it_113_dataset_samples_normal(client):
    """IT-113 数据集样本：返回分页结构与样本项，含提交标识与特征。[AI生成]"""
    dataset = envelope(client.get("/datasets"))["items"][0]

    response = client.get(f"/datasets/{dataset['id']}/samples", params={"page": 1, "size": 5})

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"total", "page", "size", "items"}, f"字段不足：{sorted(data)}"
    assert data["total"] == int(dataset["sample_count"])
    assert data["items"], "数据集应有样本"
    item = data["items"][0]
    assert set(item) >= {"commit_hash", "is_defect_introducing", "features"}, f"字段不足：{sorted(item)}"
    assert isinstance(item["features"], dict) and item["features"]


def test_it_114_dataset_samples_missing_auth(anon):
    """IT-114 数据集样本：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/datasets/1/samples"), 401, "UNAUTHORIZED")


def test_it_115_dataset_samples_not_found(client):
    """IT-115 数据集样本：不存在的数据集返回 404 DATASET_NOT_FOUND。[AI生成]"""
    api_error(client.get("/datasets/999999/samples"), 404, "DATASET_NOT_FOUND")


def test_it_116_dataset_samples_boundary_pagination(client):
    """IT-116 数据集样本（边界）：page=0 返回 422；超出末页返回空集且 total 不变。[AI生成]"""
    dataset = envelope(client.get("/datasets"))["items"][0]
    validation_error(client.get(f"/datasets/{dataset['id']}/samples", params={"page": 0}))

    first = envelope(client.get(f"/datasets/{dataset['id']}/samples", params={"page": 1, "size": 1}))
    beyond = envelope(client.get(f"/datasets/{dataset['id']}/samples", params={"page": 99999, "size": 20}))
    assert beyond["items"] == []
    assert beyond["total"] == first["total"]
