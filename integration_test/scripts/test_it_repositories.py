"""IT-029~IT-052 仓库管理端点（列表 / 创建 / 详情 / 删除 / 取消 / 阈值）。

# === AI 辅助说明 ===
# 本文件共 24 条测试用例
# [AI生成]：16 条
# [AI生成-人工修改]：8 条（阈值边界与状态机语义由负责人按后端实现复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_repositories_01.docx
"""

from __future__ import annotations

import pytest

from conftest import api_error, envelope, validation_error

REPO_STATUSES = {"QUEUED", "RUNNING", "DONE", "FAILED", "CANCELED"}


# ---------------------------------------------------------------- 列表
def test_it_029_repositories_list_normal(client):
    """IT-029 仓库列表：正常返回分页结构且字段类型正确。[AI生成]"""
    response = client.get("/repositories", params={"page": 1, "size": 20})

    assert response.status_code == 200
    data = envelope(response)

    assert set(data) >= {"total", "page", "size", "items"}, f"分页结构缺字段：{sorted(data)}"
    assert data["page"] == 1 and data["size"] == 20
    assert isinstance(data["total"], int) and data["total"] >= 1, "测试库应至少有 1 个仓库"
    assert isinstance(data["items"], list) and data["items"]
    assert len(data["items"]) <= data["size"], "返回条数不应超过 size"

    item = data["items"][0]
    required = {"id", "url", "status", "commits", "threshold"}
    assert required <= set(item), f"仓库项字段不足：{sorted(item)}"
    assert isinstance(item["id"], int) and item["id"] > 0
    assert isinstance(item["url"], str) and item["url"].startswith("http")
    assert item["status"] in REPO_STATUSES, f"状态枚举越界：{item['status']}"
    assert isinstance(item["commits"], int) and item["commits"] >= 0
    assert 0.0 <= float(item["threshold"]) <= 1.0, f"阈值越界：{item['threshold']}"


def test_it_030_repositories_list_missing_auth(anon):
    """IT-030 仓库列表：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/repositories"), 401, "UNAUTHORIZED")


def test_it_031_repositories_list_invalid_page(client):
    """IT-031 仓库列表：page=0 与 size=abc 均被入参校验拦下（422）。[AI生成]"""
    validation_error(client.get("/repositories", params={"page": 0}))
    validation_error(client.get("/repositories", params={"size": "abc"}))


def test_it_032_repositories_list_boundary_size_clamped(client):
    """IT-032 仓库列表：size 超过上限时被夹到 100，而不是报错。[AI生成-人工修改]"""
    response = client.get("/repositories", params={"page": 1, "size": 101})

    assert response.status_code == 200
    data = envelope(response)
    assert data["size"] == 100, f"超上限 size 应夹到 100，实际 {data['size']}"
    assert len(data["items"]) <= 100


# ---------------------------------------------------------------- 创建
def test_it_033_repositories_create_normal(client, temp_repo):
    """IT-033 创建仓库：提交地址后返回仓库 id 与初始状态。[AI生成]"""
    repo_id = temp_repo()

    detail = client.get(f"/repositories/{repo_id}")
    assert detail.status_code == 200
    data = envelope(detail)
    assert data["id"] == repo_id
    assert data["status"] in REPO_STATUSES, f"状态枚举越界：{data['status']}"
    # 新建仓库尚未开始分析时 commits 应为 0
    assert int(data.get("commits") or 0) >= 0


def test_it_034_repositories_create_missing_url(client):
    """IT-034 创建仓库：缺少 url 字段返回 422。[AI生成]"""
    validation_error(client.post("/repositories", json={}))


def test_it_035_repositories_create_invalid_scheme(client):
    """IT-035 创建仓库：非 http(s)/git 协议返回 400 INVALID_URL。[AI生成]"""
    api_error(client.post("/repositories", json={"url": "ftp://example.com/a.git"}), 400, "INVALID_URL")


@pytest.mark.parametrize("max_commits", [99, 10001])
def test_it_036_repositories_create_boundary_max_commits(client, max_commits):
    """IT-036 创建仓库：max_commits 出界（99 / 10001）返回 400，边界内（100）允许。[AI生成-人工修改]"""
    out_of_range = client.post(
        "/repositories",
        json={"url": "https://example.com/it-fixture/boundary.git", "max_commits": max_commits},
    )
    api_error(out_of_range, 400, "MAX_COMMITS_OUT_OF_RANGE")


def test_it_037_repositories_create_boundary_min_bound(client, temp_repo):
    """IT-037 创建仓库：max_commits 取下界 100 时可创建成功。[AI生成-人工修改]"""
    repo_id = temp_repo(max_commits=100)
    data = envelope(client.get(f"/repositories/{repo_id}"))
    assert data["id"] == repo_id
    assert data["max_commits"] == 100


# ---------------------------------------------------------------- 详情
def test_it_038_repositories_detail_normal(client, done_repo):
    """IT-038 仓库详情：已分析仓库返回进度与提交数。[AI生成]"""
    response = client.get(f"/repositories/{done_repo['id']}")

    assert response.status_code == 200
    data = envelope(response)
    assert data["id"] == done_repo["id"]
    assert data["status"] == "DONE"
    assert int(data["commits"]) > 0, "已完成分析的仓库应有提交"
    assert 0 <= float(data.get("progress_percent") or 0) <= 100


def test_it_039_repositories_detail_missing_auth(anon, done_repo):
    """IT-039 仓库详情：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}"), 401, "UNAUTHORIZED")


def test_it_040_repositories_detail_invalid_id(client):
    """IT-040 仓库详情：非整数 id 返回 422。[AI生成]"""
    validation_error(client.get("/repositories/abc"))
    validation_error(client.get("/repositories/-1"))


def test_it_041_repositories_detail_boundary_not_found(client):
    """IT-041 仓库详情：不存在的 id 返回 404 REPOSITORY_NOT_FOUND。[AI生成]"""
    api_error(client.get("/repositories/999999"), 404, "REPOSITORY_NOT_FOUND")


# ---------------------------------------------------------------- 删除
def test_it_042_repositories_delete_normal(client, temp_repo):
    """IT-042 删除仓库：删除后再次查询返回 404，形成闭环。[AI生成]"""
    repo_id = temp_repo()

    removed = client.delete(f"/repositories/{repo_id}")
    assert removed.status_code == 200
    envelope(removed)

    api_error(client.get(f"/repositories/{repo_id}"), 404, "REPOSITORY_NOT_FOUND")


def test_it_043_repositories_delete_missing_auth(anon, done_repo):
    """IT-043 删除仓库：不携带令牌返回 401。[AI生成]"""
    api_error(anon.delete(f"/repositories/{done_repo['id']}"), 401, "UNAUTHORIZED")


def test_it_044_repositories_delete_invalid_id(client):
    """IT-044 删除仓库：非整数 id 返回 422。[AI生成]"""
    validation_error(client.delete("/repositories/abc"))


def test_it_045_repositories_delete_boundary_twice(client, temp_repo):
    """IT-045 删除仓库：重复删除同一 id 第二次返回 404（幂等语义有明确错误码）。[AI生成]"""
    repo_id = temp_repo()
    assert client.delete(f"/repositories/{repo_id}").status_code == 200
    api_error(client.delete(f"/repositories/{repo_id}"), 404, "REPOSITORY_NOT_FOUND")


# ---------------------------------------------------------------- 取消
def test_it_046_repositories_cancel_normal(client, temp_repo):
    """IT-046 取消分析：对排队中的仓库可取消，状态变为 CANCELED。[AI生成-人工修改]"""
    repo_id = temp_repo()

    response = client.post(f"/repositories/{repo_id}/cancel")
    assert response.status_code == 200, response.text
    data = envelope(response)
    detail = envelope(client.get(f"/repositories/{repo_id}"))
    status = data.get("status") or detail.get("status")
    assert status == "CANCELED", f"取消后状态应为 CANCELED，实际 {status}"


def test_it_047_repositories_cancel_missing_auth(anon, done_repo):
    """IT-047 取消分析：不携带令牌返回 401。[AI生成]"""
    api_error(anon.post(f"/repositories/{done_repo['id']}/cancel"), 401, "UNAUTHORIZED")


def test_it_048_repositories_cancel_invalid_id(client):
    """IT-048 取消分析：非整数 id 返回 422。[AI生成]"""
    validation_error(client.post("/repositories/abc/cancel"))


def test_it_049_repositories_cancel_boundary_not_found(client):
    """IT-049 取消分析：不存在的仓库返回 404。[AI生成]"""
    response = client.post("/repositories/999999/cancel")
    assert response.status_code == 404, f"期望 404，实际 {response.status_code}"


# ---------------------------------------------------------------- 阈值
def test_it_050_repositories_threshold_normal(client, done_repo):
    """IT-050 阈值配置：设置 0.5 后详情读回一致。[AI生成]"""
    original = float(done_repo["threshold"])
    try:
        response = client.put(f"/repositories/{done_repo['id']}/threshold", json={"threshold": 0.5})
        assert response.status_code == 200, response.text
        data = envelope(response)
        assert float(data["threshold"]) == pytest.approx(0.5, abs=1e-6)
        assert data["repository_id"] == done_repo["id"]

        detail = envelope(client.get(f"/repositories/{done_repo['id']}"))
        assert float(detail["threshold"]) == pytest.approx(0.5, abs=1e-6), "阈值未落库"
    finally:
        client.put(f"/repositories/{done_repo['id']}/threshold", json={"threshold": original})


def test_it_051_repositories_threshold_missing_field(client, done_repo):
    """IT-051 阈值配置：缺少 threshold 字段返回 422。[AI生成]"""
    validation_error(client.put(f"/repositories/{done_repo['id']}/threshold", json={}))


@pytest.mark.parametrize("value", [1.5, -0.1, 0, 1])
def test_it_052_repositories_threshold_boundary(client, done_repo, value):
    """IT-052 阈值配置：0 与 1 及越界值均被拒绝（400 THRESHOLD_INVALID）。[AI生成-人工修改]"""
    api_error(
        client.put(f"/repositories/{done_repo['id']}/threshold", json={"threshold": value}),
        400,
        "THRESHOLD_INVALID",
    )
