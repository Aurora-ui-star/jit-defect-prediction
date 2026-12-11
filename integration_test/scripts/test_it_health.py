"""IT-001~IT-004 健康检查端点。

# === AI 辅助说明 ===
# 本文件共 4 条测试用例
# [AI生成]：2 条
# [AI生成-人工修改]：2 条（响应字段与状态语义由负责人按后端实现复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_health_01.docx
"""

from __future__ import annotations

from conftest import api_error, envelope


def test_it_001_health_normal(client):
    """IT-001 健康检查：正常调用返回服务与数据库状态。[AI生成-人工修改]"""
    response = client.get("/health")

    assert response.status_code == 200
    data = envelope(response)

    # 结构断言：健康检查必须同时报告进程与数据库
    assert set(data) >= {"status", "app", "version", "database"}, f"字段缺失：{sorted(data)}"
    assert data["status"] == "ok"
    assert data["database"] == "ok", f"数据库不健康：{data['database']}"
    assert isinstance(data["app"], str) and data["app"].strip()
    assert isinstance(data["version"], str) and data["version"].count(".") >= 1


def test_it_002_health_missing_auth_is_allowed(anon):
    """IT-002 健康检查：不携带令牌也能访问（探活接口不应要求鉴权）。[AI生成]"""
    response = anon.get("/health")

    assert response.status_code == 200
    assert envelope(response)["status"] == "ok"


def test_it_003_health_invalid_method(client):
    """IT-003 健康检查：用 POST 访问应被拒绝，返回 405。[AI生成]"""
    response = client.post("/health", json={})

    # 405 由框架产生，不带业务外壳；这里只断言方法不被接受且不返回成功码
    assert response.status_code == 405, f"期望 405，实际 {response.status_code}"


def test_it_004_health_boundary_repeatable(client):
    """IT-004 健康检查：连续调用结果稳定，无状态漂移。[AI生成]"""
    first = client.get("/health")
    second = client.get("/health")

    assert first.status_code == second.status_code == 200
    first_data = envelope(first)
    second_data = envelope(second)
    assert first_data["status"] == second_data["status"] == "ok"
    assert first_data["database"] == second_data["database"] == "ok"
    # traceId 每次请求都应不同，说明未被缓存
    assert first.json().get("traceId") != second.json().get("traceId")
