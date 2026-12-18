"""IT-077~IT-096 样本与清洗端点（样本列表 / 统计 / 清洗 / 特征分布 / 样本导出）。

# === AI 辅助说明 ===
# 本文件共 20 条测试用例
# [AI生成]：16 条
# [AI生成-人工修改]：4 条（清洗步骤枚举、统计自洽性等断言由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_samples_01.docx
"""

from __future__ import annotations

import pytest

from conftest import api_error, envelope, validation_error

CLEANING_STEPS = ("dedupe", "drop_missing", "resolve_inconsistent")


# 1) 样本列表 -------------------------------------------------------------
def test_it_077_samples_list_normal(client, done_repo):
    """IT-077 样本列表：返回分页结构，标签为布尔、特征为 14 维字典。[AI生成]"""
    response = client.get(f"/repositories/{done_repo['id']}/samples", params={"page": 1, "size": 5})

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"total", "page", "size", "items"}, f"字段不足：{sorted(data)}"
    assert data["total"] >= 1
    assert len(data["items"]) <= 5

    for item in data["items"]:
        assert set(item) >= {"commit_hash", "label", "features"}, f"字段不足：{sorted(item)}"
        assert item["label"] in (True, False, None), f"标签应为布尔或空：{item['label']}"
        features = item["features"]
        assert isinstance(features, dict) and len(features) >= 14, (
            f"应返回 Kamei 14 维特征，实际 {len(features)} 个"
        )
        for name, value in features.items():
            assert value is None or isinstance(value, (int, float)), f"特征值类型异常：{name}={value!r}"


def test_it_078_samples_list_missing_auth(anon, done_repo):
    """IT-078 样本列表：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/samples"), 401, "UNAUTHORIZED")


def test_it_079_samples_list_invalid_params(client, done_repo):
    """IT-079 样本列表：page=0 / size=abc 返回 422。[AI生成]"""
    validation_error(client.get(f"/repositories/{done_repo['id']}/samples", params={"page": 0}))
    validation_error(client.get(f"/repositories/{done_repo['id']}/samples", params={"size": "abc"}))


def test_it_080_samples_list_boundary_empty_page(client, done_repo):
    """IT-080 样本列表（边界）：翻到末页之后返回空集，total 不变。[AI生成]"""
    first = envelope(client.get(f"/repositories/{done_repo['id']}/samples", params={"page": 1, "size": 1}))
    beyond = envelope(client.get(f"/repositories/{done_repo['id']}/samples", params={"page": 9999, "size": 20}))
    assert beyond["items"] == []
    assert beyond["total"] == first["total"]


def test_it_081_samples_list_not_found(client):
    """IT-081 样本列表：不存在的仓库返回 404 REPOSITORY_NOT_FOUND。[AI生成]"""
    api_error(client.get("/repositories/999999/samples"), 404, "REPOSITORY_NOT_FOUND")


# 2) 样本统计 -------------------------------------------------------------
def test_it_082_sample_stats_normal(client, done_repo):
    """IT-082 样本统计：返回总数、已标注、缺陷数与比率，且比率与计数自洽。[AI生成-人工修改]"""
    response = client.get(f"/repositories/{done_repo['id']}/sample-stats")

    assert response.status_code == 200
    data = envelope(response)
    required = {"total", "labeled", "defects", "positive_rate", "duplicates", "missing", "inconsistent"}
    assert required <= set(data), f"字段不足：{sorted(data)}"

    total, labeled, defects = int(data["total"]), int(data["labeled"]), int(data["defects"])
    assert total >= 1
    assert 0 <= labeled <= total, f"已标注数不应超过总数：{labeled}/{total}"
    assert 0 <= defects <= labeled, f"缺陷数不应超过已标注数：{defects}/{labeled}"
    if data["positive_rate"] is not None:
        assert data["positive_rate"] == pytest.approx(defects / labeled, abs=1e-4)
    for key in ("duplicates", "missing", "inconsistent"):
        assert int(data[key]) >= 0


def test_it_083_sample_stats_missing_auth(anon, done_repo):
    """IT-083 样本统计：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/sample-stats"), 401, "UNAUTHORIZED")


def test_it_084_sample_stats_not_found(client):
    """IT-084 样本统计：不存在的仓库返回 404。[AI生成]"""
    api_error(client.get("/repositories/999999/sample-stats"), 404, "REPOSITORY_NOT_FOUND")


def test_it_085_sample_stats_boundary_stats_unchanged(client, done_repo):
    """IT-085 样本统计（边界）：连续两次读取数值一致（统计口径稳定，不因读取而改变）。[AI生成]"""
    first = envelope(client.get(f"/repositories/{done_repo['id']}/sample-stats"))
    second = envelope(client.get(f"/repositories/{done_repo['id']}/sample-stats"))
    for key in ("total", "labeled", "defects", "duplicates", "missing", "inconsistent"):
        assert first[key] == second[key], f"{key} 在两次读取间发生了变化"


# 3) 数据清洗 -------------------------------------------------------------
def test_it_086_clean_normal(client, done_repo):
    """IT-086 数据清洗：按 dedupe 步骤执行，返回执行记录且统计可读。[AI生成]"""
    response = client.post(f"/repositories/{done_repo['id']}/clean", json={"steps": ["dedupe"]})

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert isinstance(data, dict) and data, "清洗应返回执行结果"
    stats = envelope(client.get(f"/repositories/{done_repo['id']}/sample-stats"))
    assert "last_cleaning_at" in stats and stats["last_cleaning_at"], "清洗后应记录执行时间"


def test_it_087_clean_missing_auth(anon, done_repo):
    """IT-087 数据清洗：不携带令牌返回 401。[AI生成]"""
    api_error(
        anon.post(f"/repositories/{done_repo['id']}/clean", json={"steps": ["dedupe"]}),
        401,
        "UNAUTHORIZED",
    )


def test_it_088_clean_invalid_step(client, done_repo):
    """IT-088 数据清洗：未知步骤返回 400 CLEANING_OPTION_INVALID。[AI生成-人工修改]"""
    response = client.post(f"/repositories/{done_repo['id']}/clean", json={"steps": ["drop_everything"]})
    api_error(response, 400, "CLEANING_OPTION_INVALID")
    for step in CLEANING_STEPS:
        assert step in response.json()["message"], f"错误提示应列出允许的步骤，缺 {step}"


def test_it_089_clean_boundary_empty_steps(client, done_repo):
    """IT-089 数据清洗（边界）：空步骤列表返回 422。[AI生成]"""
    validation_error(client.post(f"/repositories/{done_repo['id']}/clean", json={"steps": []}))
    validation_error(client.post(f"/repositories/{done_repo['id']}/clean", json={}))


# 4) 特征分布 -------------------------------------------------------------
def test_it_090_feature_distribution_normal(client, done_repo):
    """IT-090 特征分布：按 before 阶段返回分箱，计数总和等于样本总数。[AI生成-人工修改]"""
    response = client.get(
        f"/repositories/{done_repo['id']}/feature-distribution",
        params={"feature": "f1_ns", "stage": "before"},
    )

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"feature", "stage", "available", "total", "bins"}, f"字段不足：{sorted(data)}"
    assert data["feature"] == "f1_ns" and data["stage"] == "before"
    if data["available"]:
        bins = data["bins"]
        assert bins, "available 为真时应有分箱"
        assert sum(int(b["count"]) for b in bins) == int(data["total"]), "分箱计数之和应等于总数"
        for b in bins:
            assert float(b["to"]) >= float(b["from"]), f"分箱区间非法：{b}"


def test_it_091_feature_distribution_missing_auth(anon, done_repo):
    """IT-091 特征分布：不携带令牌返回 401。[AI生成]"""
    api_error(
        anon.get(
            f"/repositories/{done_repo['id']}/feature-distribution",
            params={"feature": "f1_ns", "stage": "before"},
        ),
        401,
        "UNAUTHORIZED",
    )


def test_it_092_feature_distribution_unknown_feature(client, done_repo):
    """IT-092 特征分布：未知特征返回 400 FEATURE_UNKNOWN。[AI生成]"""
    api_error(
        client.get(
            f"/repositories/{done_repo['id']}/feature-distribution",
            params={"feature": "not_a_feature", "stage": "before"},
        ),
        400,
        "FEATURE_UNKNOWN",
    )


def test_it_093_feature_distribution_boundary_stage(client, done_repo):
    """IT-093 特征分布（边界）：缺 feature/stage 返回 422，stage 只接受 before/after。[AI生成]"""
    validation_error(client.get(f"/repositories/{done_repo['id']}/feature-distribution"))
    validation_error(
        client.get(
            f"/repositories/{done_repo['id']}/feature-distribution",
            params={"feature": "f1_ns", "stage": "during"},
        )
    )
    after = client.get(
        f"/repositories/{done_repo['id']}/feature-distribution",
        params={"feature": "f1_ns", "stage": "after"},
    )
    assert after.status_code == 200, after.text
    assert envelope(after)["stage"] == "after"


# 5) 样本导出 -------------------------------------------------------------
def test_it_094_samples_export_normal(client, done_repo):
    """IT-094 样本导出：返回 CSV，表头包含提交标识与 14 维特征列。[AI生成]"""
    response = client.get(f"/repositories/{done_repo['id']}/samples/export")

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/csv")
    header = response.text.splitlines()[0].split(",")
    assert "commit_hash" in header
    assert "is_defect_introducing" in header
    feature_columns = [c for c in header if c.startswith("f") and "_" in c]
    assert len(feature_columns) >= 14, f"应导出 14 维特征列，实际 {len(feature_columns)}"


def test_it_095_samples_export_missing_auth(anon, done_repo):
    """IT-095 样本导出：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/samples/export"), 401, "UNAUTHORIZED")


def test_it_096_samples_export_boundary_row_count(client, done_repo):
    """IT-096 样本导出（边界+非法）：导出行数与样本总数一致；非整数仓库 id 返回 422。[AI生成-人工修改]"""
    listed = envelope(client.get(f"/repositories/{done_repo['id']}/samples", params={"size": 1}))
    exported = client.get(f"/repositories/{done_repo['id']}/samples/export")
    rows = exported.text.strip().splitlines()[1:]
    assert len(rows) == int(listed["total"]), (
        f"导出行数 {len(rows)} 与样本总数 {listed['total']} 不一致"
    )
    # 参数非法：仓库 id 不是整数，应被入参校验拦下（422），而不是 500 或空 CSV
    validation_error(client.get("/repositories/abc/samples/export"))
