"""IT-153~IT-176 溯源与洞察端点（SZZ / 标签统计 / diff / 趋势 / 风险分布 / 调试概览）。

# === AI 辅助说明 ===
# 本文件共 24 条测试用例
# [AI生成]：19 条
# [AI生成-人工修改]：5 条（SZZ 三元组一致性、趋势缺陷率自洽、分布占比自洽等断言由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_szz_01.docx、prompts/integration_commits_01.docx、prompts/integration_trend_01.docx、prompts/integration_debug_01.docx
"""

from __future__ import annotations

import json

import pytest

from conftest import api_error, envelope, validation_error
from test_support.db_compat import connect_db


def _diff_file_for(db_path: str, repository_id: int) -> str:
    """从测试库取一条真实改动文件路径，供 diff 接口使用。"""
    connection = connect_db(db_path)
    try:
        row = connection.execute(
            "select file_diffs from `commit` where repository_id = ? and file_diffs is not null "
            "and length(file_diffs) > 10 limit 1",
            (repository_id,),
        ).fetchone()
    finally:
        connection.close()
    assert row, "测试库中应有带改动明细的提交"
    payload = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    if isinstance(payload, dict):
        return next(iter(payload))
    assert isinstance(payload, list) and payload, "改动明细结构异常"
    first = payload[0]
    for key in ("new_path", "file", "path", "filename"):
        if isinstance(first, dict) and first.get(key):
            return str(first[key])
    raise AssertionError(f"无法从改动明细中取出文件路径：{str(first)[:120]}")


# 1) SZZ 溯源 -------------------------------------------------------------
def test_it_153_szz_normal(client, sample_commit):
    """IT-153 SZZ 溯源：返回标注状态与修复提交列表，三元组字段自洽。[AI生成-人工修改]"""
    response = client.get(f"/commits/{sample_commit['commit_hash']}/szz")

    assert response.status_code == 200
    data = envelope(response)
    required = {"commit_hash", "labeled", "is_defect_introducing", "fix_commits"}
    assert required <= set(data), f"字段不足：{sorted(data)}"
    assert data["commit_hash"] == sample_commit["commit_hash"]
    assert isinstance(data["labeled"], bool)
    assert isinstance(data["fix_commits"], list)
    if data["labeled"]:
        assert data["is_defect_introducing"] in (True, False), "已标注时必须给出布尔标签"
        if data["is_defect_introducing"]:
            assert data["fix_commits"], "判为引入缺陷的提交应有修复提交作为依据"
    else:
        assert data["is_defect_introducing"] is None, "未标注时标签应为空"


def test_it_154_szz_missing_auth(anon, sample_commit):
    """IT-154 SZZ 溯源：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/commits/{sample_commit['commit_hash']}/szz"), 401, "UNAUTHORIZED")


def test_it_155_szz_not_found(client):
    """IT-155 SZZ 溯源：不存在的提交返回 404 COMMIT_NOT_FOUND。[AI生成]"""
    api_error(client.get("/commits/deadbeefdeadbeef/szz"), 404, "COMMIT_NOT_FOUND")


def test_it_156_szz_boundary_repository_disambiguation(client, sample_commit, done_repo):
    """IT-156 SZZ 溯源（边界）：显式 repository_id 不改变结果；repository_id=0 返回 422。[AI生成]"""
    resolved = client.get(
        f"/commits/{sample_commit['commit_hash']}/szz", params={"repository_id": done_repo["id"]}
    )
    assert resolved.status_code == 200
    assert envelope(resolved)["commit_hash"] == sample_commit["commit_hash"]

    validation_error(
        client.get(f"/commits/{sample_commit['commit_hash']}/szz", params={"repository_id": 0})
    )


# 2) 标签分布统计 ---------------------------------------------------------
def test_it_157_label_stats_normal(client, done_repo):
    """IT-157 标签统计：按年返回分桶，每桶缺陷率与计数自洽。[AI生成-人工修改]"""
    response = client.get(f"/repositories/{done_repo['id']}/label-stats")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"granularity", "buckets"}, f"字段不足：{sorted(data)}"
    assert data["granularity"] == "year"
    buckets = data["buckets"]
    assert buckets, "应有分桶数据"
    for bucket in buckets:
        required = {"period", "total", "labeled", "defects", "positive_rate"}
        assert required <= set(bucket), f"分桶字段不足：{sorted(bucket)}"
        assert 0 <= int(bucket["defects"]) <= int(bucket["labeled"]) <= int(bucket["total"])
        if int(bucket["labeled"]) > 0 and bucket["positive_rate"] is not None:
            expected = int(bucket["defects"]) / int(bucket["labeled"])
            assert float(bucket["positive_rate"]) == pytest.approx(expected, abs=1e-4)


def test_it_158_label_stats_missing_auth(anon, done_repo):
    """IT-158 标签统计：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/label-stats"), 401, "UNAUTHORIZED")


def test_it_159_label_stats_invalid_granularity(client, done_repo):
    """IT-159 标签统计：granularity 只接受 year/month，非法值返回 422。[AI生成]"""
    validation_error(
        client.get(f"/repositories/{done_repo['id']}/label-stats", params={"granularity": "week"})
    )


def test_it_160_label_stats_boundary_month(client, done_repo):
    """IT-160 标签统计（边界）：按月粒度可查，周期格式为 YYYY-MM。[AI生成]"""
    response = client.get(
        f"/repositories/{done_repo['id']}/label-stats", params={"granularity": "month"}
    )
    assert response.status_code == 200
    data = envelope(response)
    assert data["granularity"] == "month"
    if data["buckets"]:
        period = data["buckets"][0]["period"]
        assert len(period.split("-")) == 2, f"月粒度周期格式应为 YYYY-MM：{period}"


# 3) 提交 diff ------------------------------------------------------------
def test_it_161_commit_diff_normal(client, done_repo, db_path):
    """IT-161 提交 diff：返回逐行改动，行号单调且标记 in_change。[AI生成]"""
    file_path = _diff_file_for(db_path, done_repo["id"])
    commit_hash = envelope(
        client.get(f"/repositories/{done_repo['id']}/predictions", params={"size": 1})
    )["items"][0]["commit_hash"]

    response = client.get(f"/commits/{commit_hash}/diff", params={"file": file_path})

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"commit_hash", "file", "available", "lines"}, f"字段不足：{sorted(data)}"
    assert data["file"] == file_path
    if data["available"]:
        lines = data["lines"]
        assert lines, "available 为真时应有改动行"
        numbers = [int(line["line"]) for line in lines]
        assert numbers == sorted(numbers), "行号应单调递增"
        assert any(line.get("in_change") for line in lines), "至少应有一行标记为改动"
        assert {line["type"] for line in lines} <= {"context", "add", "del", "change"}, (
            f"行类型越界：{ {line['type'] for line in lines} }"
        )


def test_it_162_commit_diff_missing_auth(anon, sample_commit):
    """IT-162 提交 diff：不携带令牌返回 401。[AI生成]"""
    api_error(
        anon.get(f"/commits/{sample_commit['commit_hash']}/diff", params={"file": "a.txt"}),
        401,
        "UNAUTHORIZED",
    )


def test_it_163_commit_diff_missing_file_param(client, sample_commit):
    """IT-163 提交 diff：缺少 file 参数返回 422（必填）。[AI生成]"""
    detail = validation_error(client.get(f"/commits/{sample_commit['commit_hash']}/diff"))
    assert any(item["loc"][-1] == "file" for item in detail), detail


def test_it_164_commit_diff_boundary_unknown_file(client, done_repo):
    """IT-164 提交 diff（边界）：不存在的文件给出可判定的结果，而不是 500。[AI生成]"""
    commit_hash = envelope(
        client.get(f"/repositories/{done_repo['id']}/predictions", params={"size": 1})
    )["items"][0]["commit_hash"]

    response = client.get(f"/commits/{commit_hash}/diff", params={"file": "not/exist/at/all.java"})
    assert response.status_code in (200, 404), f"不应 500，实际 {response.status_code}"
    if response.status_code == 200:
        data = envelope(response)
        assert data["available"] is False, "不存在的文件 available 应为 false"


# 4) 缺陷引入趋势 ---------------------------------------------------------
def test_it_165_trend_normal(client, done_repo):
    """IT-165 趋势：返回月度点位，缺陷率与计数自洽。[AI生成-人工修改]"""
    response = client.get(f"/repositories/{done_repo['id']}/trend")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"repository_id", "granularity", "points"}, f"字段不足：{sorted(data)}"
    assert data["repository_id"] == done_repo["id"]
    assert data["points"], "应有趋势点位"
    for point in data["points"]:
        assert set(point) >= {"period", "commits", "defects" if "defects" in point else "defect_commits"}
        assert int(point["commits"]) >= 0
        if int(point["commits"]) > 0 and point.get("defect_rate") is not None:
            assert 0.0 <= float(point["defect_rate"]) <= 1.0


def test_it_166_trend_missing_auth(anon, done_repo):
    """IT-166 趋势：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/trend"), 401, "UNAUTHORIZED")


def test_it_167_trend_not_found(client):
    """IT-167 趋势：不存在的仓库返回 404。[AI生成]"""
    api_error(client.get("/repositories/999999/trend"), 404, "REPOSITORY_NOT_FOUND")


def test_it_168_trend_boundary_repeatable(client, done_repo):
    """IT-168 趋势（边界）：连续两次读取点位数量和周期一致。[AI生成]"""
    first = envelope(client.get(f"/repositories/{done_repo['id']}/trend"))
    second = envelope(client.get(f"/repositories/{done_repo['id']}/trend"))
    assert len(first["points"]) == len(second["points"])
    assert [p["period"] for p in first["points"]] == [p["period"] for p in second["points"]]


# 5) 模块风险分布 ---------------------------------------------------------
def test_it_169_risk_distribution_normal(client, done_repo):
    """IT-169 风险分布：按模块返回提交数与高风险占比，占比与计数自洽。[AI生成-人工修改]"""
    response = client.get(f"/repositories/{done_repo['id']}/risk-distribution")

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"repository_id", "modules"}, f"字段不足：{sorted(data)}"
    modules = data["modules"]
    assert modules, "应有模块分布"
    for module in modules:
        assert set(module) >= {"module", "commits", "high_risk_commits", "high_risk_share"}
        commits = int(module["commits"])
        high = int(module["high_risk_commits"])
        assert 0 <= high <= commits, f"高风险数超出模块提交数：{module}"
        if commits > 0:
            assert float(module["high_risk_share"]) == pytest.approx(high / commits, abs=1e-4)


def test_it_170_risk_distribution_missing_auth(anon, done_repo):
    """IT-170 风险分布：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get(f"/repositories/{done_repo['id']}/risk-distribution"), 401, "UNAUTHORIZED")


def test_it_171_risk_distribution_not_found(client):
    """IT-171 风险分布：不存在的仓库返回 404。[AI生成]"""
    api_error(client.get("/repositories/999999/risk-distribution"), 404, "REPOSITORY_NOT_FOUND")


def test_it_172_risk_distribution_boundary_sum(client, done_repo):
    """IT-172 风险分布（边界）：单模块提交数不超过仓库总数，高风险总数不超过仓库总数。[AI生成-人工修改]"""
    data = envelope(client.get(f"/repositories/{done_repo['id']}/risk-distribution"))
    total_commits = int(done_repo["commits"])
    for module in data["modules"]:
        assert int(module["commits"]) <= total_commits, (
            f"模块 {module['module']} 的提交数 {module['commits']} 超过仓库总数 {total_commits}"
        )
    # 一个提交可能改动多个模块，因此模块计数之和允许超过仓库提交数；
    # 但高风险提交按模块去重后的总量不应超过仓库提交总数。
    high_risk_total = sum(int(module["high_risk_commits"]) for module in data["modules"])
    assert high_risk_total <= total_commits, (
        f"各模块高风险数之和 {high_risk_total} 超过仓库提交总数 {total_commits}"
    )


# 6) 调试概览 -------------------------------------------------------------
def test_it_173_debug_overview_normal(client, done_repo):
    """IT-173 调试概览：返回仓库、提交与特征侧统计，供消融对比使用。[AI生成]"""
    response = client.get("/debug/overview", params={"repository_id": done_repo["id"]})

    assert response.status_code == 200
    data = envelope(response)
    assert set(data) >= {"repository", "commits"}, f"字段不足：{sorted(data)}"
    assert data["repository"]["id"] == done_repo["id"]
    commits = data["commits"]
    assert int(commits["total"]) > 0
    assert int(commits["labeled"]) <= int(commits["total"])
    assert int(commits["defects"]) <= int(commits["labeled"])


def test_it_174_debug_overview_missing_auth(anon, done_repo):
    """IT-174 调试概览：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/debug/overview", params={"repository_id": done_repo["id"]}), 401, "UNAUTHORIZED")


def test_it_175_debug_overview_missing_param(client):
    """IT-175 调试概览：缺少必填 repository_id 返回 422。[AI生成]"""
    validation_error(client.get("/debug/overview"))


def test_it_176_debug_overview_boundary_unknown_repo(client):
    """IT-176 调试概览（边界）：不存在的仓库返回 404，而不是空对象。[AI生成]"""
    api_error(client.get("/debug/overview", params={"repository_id": 999999}), 404, "REPOSITORY_NOT_FOUND")
