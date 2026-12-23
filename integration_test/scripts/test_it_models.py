"""IT-117~IT-136 模型管理与评估端点（清单 / 全局训练 / 数据集训练 / 删除 / 评估）。

# === AI 辅助说明 ===
# 本文件共 20 条测试用例
# [AI生成]：17 条
# [AI生成-人工修改]：3 条（指标取值范围、生效模型保护等断言由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_models_01.docx
"""

from __future__ import annotations

import pytest

from conftest import api_error, envelope, validation_error
from test_support.db_compat import connect_db


# 1) 模型清单 -------------------------------------------------------------
def test_it_117_models_list_normal(client):
    """IT-117 模型清单：返回全部模型，指标字段类型正确且在合理区间。[AI生成]"""
    response = client.get("/models")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"total", "items"}, f"字段不足：{sorted(data)}"
    # total 是库内总数，items 是当前页；列表接口可能分页，因此要求 total ≥ 当页条数
    assert int(data["total"]) >= len(data["items"]) >= 1

    for item in data["items"]:
        required = {"id", "name", "model_type", "feature_set", "is_active"}
        assert required <= set(item), f"模型项字段不足：{sorted(item)}"
        assert isinstance(item["id"], int) and item["id"] > 0
        if item["feature_set"] is not None:
            assert item["feature_set"] in {"kamei14", "kamei14+semantic"}, (
                f"特征集枚举越界：{item['feature_set']}"
            )
        for metric in ("auc", "f1", "precision", "recall"):
            value = item.get(metric)
            if value is not None:
                assert 0.0 <= float(value) <= 1.0, f"{metric} 越界：{value}"


def test_it_118_models_list_missing_auth(anon):
    """IT-118 模型清单：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/models"), 401, "UNAUTHORIZED")


def test_it_119_models_list_invalid_repository(client):
    """IT-119 模型清单：repository_id 非整数返回 422。[AI生成]"""
    validation_error(client.get("/models", params={"repository_id": "abc"}))


def test_it_120_models_list_boundary_scope_filter(client):
    """IT-120 模型清单（边界）：scope=global 只返回全局模型，且不含仓库归属。[AI生成-人工修改]"""
    response = client.get("/models", params={"scope": "global"})

    assert response.status_code == 200
    data = envelope(response)
    for item in data["items"]:
        assert item["scope"] == "global", f"过滤失效：{item['scope']}"
        assert item.get("repository_id") is None, "全局模型不应带 repository_id"


# 2) 全局训练 -------------------------------------------------------------
def test_it_121_models_global_normal(client):
    """IT-121 全局训练：训练完成后返回模型记录与指标，可被清单查到。[AI生成]"""
    response = client.post("/models/global", json={"models": ["logistic"], "train_ratio": 0.8})

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert isinstance(data.get("id"), int) and data["id"] > 0, f"应返回新模型 id：{data}"
    assert data["model_type"] == "logistic"
    assert data["feature_set"] in {"kamei14", "kamei14+semantic"}

    evaluated = client.post(f"/models/{data['id']}/evaluate")
    assert evaluated.status_code == 200, evaluated.text
    metrics = envelope(evaluated)
    assert 0.0 <= float(metrics["metrics"]["auc"]) <= 1.0, f"AUC 越界：{metrics['metrics']['auc']}"

    listed = envelope(client.get("/models", params={"scope": "global"}))
    assert any(item["id"] == data["id"] for item in listed["items"]), "新训练的模型应出现在清单中"

    client.delete(f"/models/{data['id']}")


def test_it_122_models_global_missing_auth(anon):
    """IT-122 全局训练：不携带令牌返回 401。[AI生成]"""
    api_error(anon.post("/models/global", json={"models": ["logistic"]}), 401, "UNAUTHORIZED")


def test_it_123_models_global_invalid_model(client):
    """IT-123 全局训练：未知算法名返回 400 TRAIN_CONFIG_INVALID。[AI生成]"""
    api_error(
        client.post("/models/global", json={"models": ["not_a_model"]}), 400, "TRAIN_CONFIG_INVALID"
    )


def test_it_124_models_global_boundary_ratio(client):
    """IT-124 全局训练（边界）：train_ratio 越界（0.4 / 0.95）返回 400。[AI生成-人工修改]"""
    for ratio in (0.4, 0.95):
        api_error(
            client.post("/models/global", json={"models": ["logistic"], "train_ratio": ratio}),
            400,
            "TRAIN_CONFIG_INVALID",
        )


# 3) 数据集训练 -----------------------------------------------------------
def test_it_125_models_dataset_normal(client):
    """IT-125 数据集训练：提交后返回批号与切分规模，训练异步执行。[AI生成]"""
    dataset = envelope(client.get("/datasets"))["items"][0]
    response = client.post(
        "/models/dataset", json={"dataset_id": dataset["id"], "models": ["logistic"], "train_ratio": 0.8}
    )

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"batch_id", "dataset_id", "status", "split"}, f"字段不足：{sorted(data)}"
    assert data["dataset_id"] == dataset["id"]
    assert data["status"] in {"QUEUED", "RUNNING", "DONE"}
    split = data["split"]
    assert int(split["train_samples"]) > 0 and int(split["test_samples"]) > 0
    assert int(split["train_samples"]) + int(split["test_samples"]) <= int(dataset["sample_count"])


def test_it_126_models_dataset_missing_auth(anon):
    """IT-126 数据集训练：不携带令牌返回 401。[AI生成]"""
    api_error(anon.post("/models/dataset", json={"dataset_id": 1, "models": ["logistic"]}), 401, "UNAUTHORIZED")


def test_it_127_models_dataset_not_found(client):
    """IT-127 数据集训练：不存在的数据集返回 404 DATASET_NOT_FOUND。[AI生成]"""
    api_error(
        client.post("/models/dataset", json={"dataset_id": 999999, "models": ["logistic"]}),
        404,
        "DATASET_NOT_FOUND",
    )


def test_it_128_models_dataset_boundary_missing_id(client):
    """IT-128 数据集训练（边界）：缺少 dataset_id 返回 422。[AI生成]"""
    validation_error(client.post("/models/dataset", json={"models": ["logistic"]}))


# 4) 删除模型 -------------------------------------------------------------
def test_it_129_models_delete_normal(client, db_path):
    """IT-129 删除模型：删除后清单中不再出现，再次删除返回 404。[AI生成-人工修改]

    直接插库造样本，必须带上当前账号的 `owner_id`。租户隔离后删除接口按
    `owner_id` 过滤，owner 为空的记录属于「无主模型」，删除时按不存在处理（404）。
    原实现没写 owner_id，在本机可过、在隔离后的版本必失败。
    """
    me = envelope(client.get("/auth/me"))
    connection = connect_db(db_path)
    try:
        cursor = connection.execute(
            "insert into model_run (name, model_type, is_active, status, owner_id)"
            " values (?, ?, 0, 'DONE', ?)",
            ("it-dummy-delete", "logistic", me["id"]),
        )
        connection.commit()
        model_id = cursor.lastrowid
    finally:
        connection.close()

    try:
        removed = client.delete(f"/models/{model_id}")
        assert removed.status_code == 200, removed.text
        envelope(removed)

        listed = envelope(client.get("/models"))
        assert all(item["id"] != model_id for item in listed["items"]), "删除后不应仍在清单中"
        api_error(client.delete(f"/models/{model_id}"), 404, "MODEL_RUN_NOT_FOUND")
    finally:
        # 断言失败也要把造出来的记录收掉，避免脏数据影响下一轮
        connection = connect_db(db_path)
        try:
            connection.execute("delete from model_run where id = ?", (model_id,))
            connection.commit()
        finally:
            connection.close()


def test_it_130_models_delete_missing_auth(anon):
    """IT-130 删除模型：不携带令牌返回 401。[AI生成]"""
    api_error(anon.delete("/models/1"), 401, "UNAUTHORIZED")


def test_it_131_models_delete_invalid_id(client):
    """IT-131 删除模型：非整数 id 返回 422。[AI生成]"""
    validation_error(client.delete("/models/abc"))


def test_it_132_models_delete_boundary_not_found(client):
    """IT-132 删除模型（边界）：不存在的模型返回 404 MODEL_RUN_NOT_FOUND。[AI生成]"""
    api_error(client.delete("/models/999999"), 404, "MODEL_RUN_NOT_FOUND")


# 5) 模型评估 -------------------------------------------------------------
def test_it_133_models_evaluate_normal(client, done_repo):
    """IT-133 模型评估：对已训练模型重算指标，返回样本数与指标字典。[AI生成]"""
    models = envelope(client.get("/models", params={"repository_id": done_repo["id"]}))["items"]
    evaluated = next((m for m in models if m.get("evaluated_at")), None)
    if evaluated is None:
        pytest.skip("该仓库暂无已评估模型，跳过评估接口用例")

    response = client.post(f"/models/{evaluated['id']}/evaluate")

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"model_run_id", "samples", "metrics", "threshold"}, f"字段不足：{sorted(data)}"
    assert data["model_run_id"] == evaluated["id"]
    assert int(data["samples"]) > 0
    assert isinstance(data["metrics"], dict) and data["metrics"]
    for name in ("auc", "f1", "precision", "recall", "mcc"):
        if name in data["metrics"] and data["metrics"][name] is not None:
            value = float(data["metrics"][name])
            assert 0.0 <= value <= 1.0, f"指标 {name} 越界：{value}"


def test_it_134_models_evaluate_missing_auth(anon):
    """IT-134 模型评估：不携带令牌返回 401。[AI生成]"""
    api_error(anon.post("/models/1/evaluate"), 401, "UNAUTHORIZED")


def test_it_135_models_evaluate_not_found(client):
    """IT-135 模型评估：不存在的模型返回 404 MODEL_RUN_NOT_FOUND。[AI生成]"""
    api_error(client.post("/models/999999/evaluate"), 404, "MODEL_RUN_NOT_FOUND")


def test_it_136_models_evaluate_boundary_invalid_id(client):
    """IT-136 模型评估（边界）：非整数 id 返回 422。[AI生成]"""
    validation_error(client.post("/models/abc/evaluate"))
