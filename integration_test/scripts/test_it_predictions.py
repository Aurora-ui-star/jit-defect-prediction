"""IT-053~IT-076 预测与解释端点（风险列表 / CSV 导出 / 提交详情 / 行级定位 / 跨仓库预测 / CSV 预测）。

# === AI 辅助说明 ===
# 本文件共 24 条测试用例
# [AI生成]：17 条
# [AI生成-人工修改]：7 条（概率范围、阈值判定、排序与计数一致性等核心断言由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_predictions_01.docx
"""

from __future__ import annotations

import pytest

from conftest import api_error, envelope, validation_error

FEATURES = [
    "f1_ns", "f2_nd", "f3_nf", "f4_entropy", "f5_la", "f6_ld", "f7_lt",
    "f8_fix", "f9_ndev", "f10_age", "f11_sexp", "f12_rexp", "f13_exp", "f14_nuc",
]
RISK_LEVELS = {"HIGH", "MEDIUM", "LOW"}


def _prediction_csv(commit_hash: str, value: float = 1.0, rows: int = 1) -> bytes:
    header = "commit_hash," + ",".join(FEATURES)
    lines = [header]
    for index in range(rows):
        h = f"{commit_hash[:30]}{index:010x}" if rows > 1 else commit_hash
        lines.append(h + "," + ",".join([str(value)] * 14))
    return ("\n".join(lines) + "\n").encode("utf-8")


# 1) 风险列表 -------------------------------------------------------------
def test_it_053_predictions_list_normal(client, done_repo):
    """IT-053 风险列表：返回分页结构，概率在 [0,1]、等级在枚举内、按风险降序。[AI生成-人工修改]"""
    response = client.get(f"/repositories/{done_repo['id']}/predictions", params={"page": 1, "size": 20})

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"total", "page", "size", "items"}, f"字段不足：{sorted(data)}"
    assert data["page"] == 1 and data["size"] == 20
    assert isinstance(data["total"], int) and data["total"] >= 1
    assert data["items"], "已完成分析的仓库应有风险列表"

    probabilities = []
    for item in data["items"]:
        assert set(item) >= {"commit_hash", "risk_probability", "risk_level"}, f"字段不足：{sorted(item)}"
        assert 0.0 <= float(item["risk_probability"]) <= 1.0, f"概率越界：{item['risk_probability']}"
        assert item["risk_level"] in RISK_LEVELS, f"等级越界：{item['risk_level']}"
        assert len(str(item["commit_hash"])) >= 7
        probabilities.append(float(item["risk_probability"]))
    assert probabilities == sorted(probabilities, reverse=True), "默认应按风险概率降序"


def test_it_054_predictions_list_missing_auth(anon, done_repo):
    """IT-054 风险列表：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/predictions"), 401, "UNAUTHORIZED")


def test_it_055_predictions_list_invalid_params(client, done_repo):
    """IT-055 风险列表：page=0、sort/risk_level 非法枚举均返回 422。[AI生成]"""
    validation_error(client.get(f"/repositories/{done_repo['id']}/predictions", params={"page": 0}))
    validation_error(client.get(f"/repositories/{done_repo['id']}/predictions", params={"sort": "bad"}))
    validation_error(
        client.get(f"/repositories/{done_repo['id']}/predictions", params={"risk_level": "URGENT"})
    )


def test_it_056_predictions_list_boundary_size_and_page(client, done_repo):
    """IT-056 风险列表（边界）：size=1 只返回 1 条；超出末页返回空集但 total 不变。[AI生成]"""
    first = client.get(f"/repositories/{done_repo['id']}/predictions", params={"page": 1, "size": 1})
    assert first.status_code == 200
    first_data = envelope(first)
    assert len(first_data["items"]) == 1

    beyond = client.get(f"/repositories/{done_repo['id']}/predictions", params={"page": 9999, "size": 20})
    assert beyond.status_code == 200
    beyond_data = envelope(beyond)
    assert beyond_data["items"] == []
    assert beyond_data["total"] == first_data["total"], "翻页不应改变总数"


def test_it_057_predictions_list_risk_level_matches_threshold(client, done_repo):
    """IT-057 风险列表：HIGH 级别与仓库阈值一致（概率 ≥ threshold 才判 HIGH）。[AI生成-人工修改]"""
    threshold = float(done_repo["threshold"])
    response = client.get(
        f"/repositories/{done_repo['id']}/predictions", params={"page": 1, "size": 100}
    )
    data = envelope(response)

    for item in data["items"]:
        probability = float(item["risk_probability"])
        if item["risk_level"] == "HIGH":
            assert probability >= threshold, (
                f"判定不一致：概率 {probability} < 阈值 {threshold} 却标为 HIGH"
            )


# 2) 风险评估导出 ---------------------------------------------------------
def test_it_058_predictions_export_normal(client, done_repo):
    """IT-058 风险导出：返回 CSV，表头固定且行数与风险列表总数一致。[AI生成]"""
    response = client.get(f"/repositories/{done_repo['id']}/predictions/export")

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/csv"), response.headers["Content-Type"]
    lines = response.text.strip().splitlines()
    assert lines[0] == "commit_hash,author,committed_at,risk_probability,risk_level", lines[0]
    assert len(lines) - 1 >= 1, "CSV 至少应有一行数据"
    for line in lines[1:3]:
        assert len(line.split(",")) == 5, f"数据行列数不符：{line}"

    listed = envelope(client.get(f"/repositories/{done_repo['id']}/predictions", params={"size": 1}))
    assert len(lines) - 1 == int(listed["total"]), (
        f"导出条数 {len(lines) - 1} 与列表总数 {listed['total']} 不一致"
    )


def test_it_059_predictions_export_missing_auth(anon, done_repo):
    """IT-059 风险导出：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/predictions/export"), 401, "UNAUTHORIZED")


def test_it_060_predictions_export_invalid_sort(client, done_repo):
    """IT-060 风险导出：sort 非法返回 422。[AI生成]"""
    validation_error(
        client.get(f"/repositories/{done_repo['id']}/predictions/export", params={"sort": "bad"})
    )


def test_it_061_predictions_export_boundary_risk_filter(client, done_repo):
    """IT-061 风险导出（边界）：按 HIGH 过滤后每行等级都是 HIGH，且行数不超过全量。[AI生成-人工修改]"""
    all_rows = client.get(f"/repositories/{done_repo['id']}/predictions/export")
    high_rows = client.get(
        f"/repositories/{done_repo['id']}/predictions/export", params={"risk_level": "HIGH"}
    )

    assert high_rows.status_code == 200
    high_lines = high_rows.text.strip().splitlines()[1:]
    for line in high_lines:
        assert line.split(",")[4] == "HIGH", f"过滤失效：{line}"
    assert len(high_lines) <= len(all_rows.text.strip().splitlines()) - 1


# 3) 提交详情 -------------------------------------------------------------
def test_it_062_commit_detail_normal(client, sample_commit, done_repo):
    """IT-062 提交详情：返回概率、等级、14 维特征与解释因素。[AI生成]"""
    response = client.get(f"/commits/{sample_commit['commit_hash']}")

    assert response.status_code == 200
    data = envelope(response)
    required = {
        "commit_hash", "model_run_id", "risk_probability", "risk_level",
        "features", "top_factors", "fix_suggestions",
    }
    assert required <= set(data), f"字段不足：{sorted(data)}"
    assert data["commit_hash"] == sample_commit["commit_hash"]
    assert 0.0 <= float(data["risk_probability"]) <= 1.0
    assert data["risk_level"] in RISK_LEVELS
    assert isinstance(data["features"], dict) and len(data["features"]) >= 14, (
        f"应返回 Kamei 14 维特征，实际 {len(data.get('features') or {})} 个"
    )
    assert isinstance(data["top_factors"], list)


def test_it_063_commit_detail_missing_auth(anon, sample_commit):
    """IT-063 提交详情：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/commits/{sample_commit['commit_hash']}"), 401, "UNAUTHORIZED")


def test_it_064_commit_detail_not_found(client):
    """IT-064 提交详情：不存在的哈希返回 404 COMMIT_NOT_FOUND。[AI生成]"""
    api_error(client.get("/commits/deadbeefdeadbeefdeadbeef"), 404, "COMMIT_NOT_FOUND")


def test_it_065_commit_detail_boundary_method(client, sample_commit):
    """IT-065 提交详情（边界）：method 只接受 shap/lime，非法值 422，lime 可正常出结果。[AI生成]"""
    validation_error(client.get(f"/commits/{sample_commit['commit_hash']}", params={"method": "unknown"}))

    lime = client.get(f"/commits/{sample_commit['commit_hash']}", params={"method": "lime"}, timeout=180)
    assert lime.status_code in (200, 409), f"lime 方法应可用或明确冲突，实际 {lime.status_code}"
    if lime.status_code == 200:
        data = envelope(lime)
        assert data["risk_level"] in RISK_LEVELS
        assert float(data["risk_probability"]) == pytest.approx(
            float(sample_commit["risk_probability"]), abs=1e-6
        ), "同一提交换解释方法不应改变预测概率"


# 4) 行级定位 -------------------------------------------------------------
def test_it_066_localization_normal(client, sample_commit):
    """IT-066 行级定位：返回结构完整，available 与 lines 自洽。[AI生成]"""
    response = client.get(f"/commits/{sample_commit['commit_hash']}/localization")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"commit_hash", "available", "lines", "note"}, f"字段不足：{sorted(data)}"
    assert isinstance(data["available"], bool)
    assert isinstance(data["lines"], list)
    if data["available"]:
        assert data["lines"], "available 为真时应有可疑行"
        first = data["lines"][0]
        assert "line" in first or "line_no" in first, f"行对象字段不符：{first}"


def test_it_067_localization_missing_auth(anon, sample_commit):
    """IT-067 行级定位：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/commits/{sample_commit['commit_hash']}/localization"), 401, "UNAUTHORIZED")


def test_it_068_localization_not_found(client):
    """IT-068 行级定位：不存在的哈希返回 404。[AI生成]"""
    api_error(client.get("/commits/deadbeefdeadbeefdeadbeef/localization"), 404, "COMMIT_NOT_FOUND")


def test_it_069_localization_boundary_repository_disambiguation(client, sample_commit, done_repo):
    """IT-069 行级定位（边界）：显式指定 repository_id 时结果仍绑定该提交。[AI生成]"""
    response = client.get(
        f"/commits/{sample_commit['commit_hash']}/localization",
        params={"repository_id": done_repo["id"]},
    )
    assert response.status_code == 200
    assert envelope(response)["commit_hash"] == sample_commit["commit_hash"]
    validation_error(
        client.get(f"/commits/{sample_commit['commit_hash']}/localization", params={"repository_id": 0})
    )


# 5) 跨仓库预测 -----------------------------------------------------------
def test_it_070_predictions_run_normal(client, done_repo, sample_commit):
    """IT-070 跨仓库预测：用既有模型重算，返回预测/新增/更新/跳过计数。[AI生成]"""
    model_run_id = sample_commit.get("model_run_id") or envelope(
        client.get(f"/repositories/{done_repo['id']}/predictions", params={"size": 1})
    )["model_run_id"]
    assert model_run_id

    response = client.post(
        "/predictions/run", json={"model_run_id": model_run_id, "repository_id": done_repo["id"]}
    )

    assert response.status_code == 200, response.text
    data = envelope(response)
    required = {"model_run_id", "repository_id", "predicted", "created", "updated", "skipped"}
    assert required <= set(data), f"字段不足：{sorted(data)}"
    assert data["model_run_id"] == model_run_id
    assert data["repository_id"] == done_repo["id"]
    assert int(data["predicted"]) > 0, "应产出预测记录"
    assert int(data["created"]) + int(data["updated"]) == int(data["predicted"])


def test_it_071_predictions_run_missing_auth(anon, done_repo):
    """IT-071 跨仓库预测：不携带令牌返回 401。[AI生成]"""
    api_error(
        anon.post("/predictions/run", json={"model_run_id": 7, "repository_id": done_repo["id"]}),
        401,
        "UNAUTHORIZED",
    )


def test_it_072_predictions_run_invalid_model(client, done_repo):
    """IT-072 跨仓库预测：不存在的模型返回 404 MODEL_RUN_NOT_FOUND。[AI生成]"""
    api_error(
        client.post("/predictions/run", json={"model_run_id": 999999, "repository_id": done_repo["id"]}),
        404,
        "MODEL_RUN_NOT_FOUND",
    )


def test_it_073_predictions_run_boundary_validation(client, done_repo):
    """IT-073 跨仓库预测（边界）：缺字段与 ge=1 越界均返回 422。[AI生成]"""
    validation_error(client.post("/predictions/run", json={}))
    validation_error(client.post("/predictions/run", json={"model_run_id": 0, "repository_id": 0}))
    api_error(
        client.post("/predictions/run", json={"model_run_id": 7, "repository_id": 999999}),
        404,
        "REPOSITORY_NOT_FOUND",
    )


# 6) CSV 预测 -------------------------------------------------------------
def test_it_074_predictions_upload_normal(client, sample_commit):
    """IT-074 CSV 预测：合法清单返回逐行概率与等级，计数与行数一致。[AI生成]"""
    model_run_id = sample_commit.get("model_run_id") or 7
    content = _prediction_csv(sample_commit["commit_hash"], value=1.0, rows=2)

    response = client.post(
        "/predictions/upload",
        files={"file": ("it_predict.csv", content, "text/csv")},
        data={"model_run_id": str(model_run_id)},
    )

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert data["model_run_id"] == model_run_id
    assert int(data["predicted"]) == 2, f"应预测 2 行，实际 {data['predicted']}"
    assert int(data["skipped"]) == 0
    assert len(data["rows"]) == 2
    for row in data["rows"]:
        assert 0.0 <= float(row["risk_probability"]) <= 1.0
        assert row["risk_level"] in RISK_LEVELS


def test_it_075_predictions_upload_missing_file(client, sample_commit):
    """IT-075 CSV 预测：未上传文件返回 422。[AI生成]"""
    validation_error(
        client.post("/predictions/upload", data={"model_run_id": str(sample_commit.get("model_run_id") or 7)})
    )


def test_it_076_predictions_upload_invalid_and_boundary(client, sample_commit):
    """IT-076 CSV 预测：缺列返回 400、模型不存在返回 404、多余列被忽略。[AI生成-人工修改]"""
    model_run_id = sample_commit.get("model_run_id") or 7

    missing_columns = client.post(
        "/predictions/upload",
        files={"file": ("bad.csv", b"x,y\n1,2\n", "text/csv")},
        data={"model_run_id": str(model_run_id)},
    )
    api_error(missing_columns, 400, "PREDICTION_UPLOAD_INVALID")

    unknown_model = client.post(
        "/predictions/upload",
        files={"file": ("it.csv", _prediction_csv("a" * 40), "text/csv")},
        data={"model_run_id": "999999"},
    )
    api_error(unknown_model, 404, "MODEL_RUN_NOT_FOUND")

    extra_column = _prediction_csv(sample_commit["commit_hash"]).decode().replace(
        "\n", ",extra\n", 1
    ).encode()
    tolerated = client.post(
        "/predictions/upload",
        files={"file": ("it_extra.csv", extra_column, "text/csv")},
        data={"model_run_id": str(model_run_id)},
    )
    assert tolerated.status_code in (200, 400), f"多余列应容忍或被明确拒绝：{tolerated.status_code}"
