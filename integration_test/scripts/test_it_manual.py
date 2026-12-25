"""IT-182~IT-188 人工编写的补充用例（用户可见的业务语义）。

# === AI 辅助说明 ===
# 本文件共 7 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：0 条
# [手写]：7 条
# 使用工具：无（人工编写）
# 提示词见：无

这 7 条不是四类场景矩阵的一部分，而是人工在真实使用系统时想到的、机器批量
生成不容易覆盖的问题：

- 判定的边界语义（概率正好等于阈值时算不算有缺陷）
- 结果是否可复现（同一个查询连查两次，顺序会不会变）
- 两个接口对同一条提交的说法是否一致
- 阈值只该影响判定，不该影响概率本身
- 翻页遍历会不会漏数据或重复
- 越权时返回 404 还是 403（是否泄露「这条数据存在」）
- 阈值与判定的单调关系

每条都用真实数据构造，跑完恢复原阈值，不残留状态。
"""

from __future__ import annotations

import pytest

from conftest import api_error, envelope

#: 缺陷等级只有两档（≥ 阈值即有缺陷），见 app/models/prediction.py
DEFECT_LABELS = {"HIGH", "LOW"}


def _repo(client, repo_id: int) -> dict:
    """重新取仓库详情，拿到最新阈值。"""
    return envelope(client.get(f"/repositories/{repo_id}"))


def _set_threshold(client, repo_id: int, value: float) -> None:
    response = client.put(f"/repositories/{repo_id}/threshold", json={"threshold": value})
    assert response.status_code == 200, response.text


def _find_in_list(client, repo_id: int, commit_hash: str, size: int = 100) -> dict | None:
    """在风险列表里按哈希找一条；找不到返回 None。"""
    page = 1
    while True:
        response = client.get(
            f"/repositories/{repo_id}/predictions", params={"page": page, "size": size}
        )
        assert response.status_code == 200, response.text
        data = envelope(response)
        for item in data["items"]:
            if item["commit_hash"] == commit_hash:
                return item
        if page * size >= data["total"] or not data["items"]:
            return None
        page += 1


def _find_fractional_repo(client) -> tuple[int, str, float] | None:
    """找一个有 (0,1) 区间概率的仓库/提交，阈值相等边界用例需要可写入的阈值。"""
    repositories = envelope(client.get("/repositories", params={"page": 1, "size": 100}))
    for repository in repositories.get("items", []):
        if repository.get("status") != "DONE":
            continue
        response = client.get(
            f"/repositories/{repository['id']}/predictions",
            params={"page": 1, "size": 100},
        )
        if response.status_code != 200:
            continue
        data = envelope(response)
        for item in data.get("items", []):
            probability = float(item["risk_probability"])
            if 0 < probability < 1:
                return repository["id"], item["commit_hash"], probability
    return None


def test_it_182_threshold_equal_probability_counts_as_defect(client, done_repo, sample_commit):
    """IT-182 阈值边界：概率恰好等于阈值时判为有缺陷（≥ 而非 >）。[手写]

    判定口径写的是「≥ 阈值即有缺陷」，但只有把阈值设成与概率**完全相等**才能
    真正验证这个等号。差一点（> 语义）的实现在日常数据上看不出来，
    只会在边界这一条上错判，而边界恰恰是评审最关心的部分。
    """
    found = _find_fractional_repo(client)
    if found is None:
        pytest.skip("没有处于 (0, 1) 区间的风险概率，无法验证阈值相等边界")
    repo_id, commit_hash, probability = found
    original = _repo(client, repo_id)["threshold"]
    try:
        _set_threshold(client, repo_id, probability)
        item = _find_in_list(client, repo_id, commit_hash)
        assert item is not None, "概率与阈值相等时该提交仍应出现在列表中"
        assert item["risk_level"] == "HIGH", (
            f"概率 {probability} 等于阈值 {probability} 时应判为有缺陷，实际 {item['risk_level']}"
        )
    finally:
        _set_threshold(client, repo_id, original)


def test_it_183_risk_list_is_reproducible(client, done_repo):
    """IT-183 风险列表可复现：同一参数连续查询两次，顺序完全一致。[手写]

    评审员按顺序往下看，如果两次刷新顺序不同，他就无法判断哪条看过、哪条没看。
    排序必须由数据决定，不能依赖数据库返回的偶然顺序。
    """
    params = {"page": 1, "size": 50, "sort": "risk_desc"}
    first = envelope(client.get(f"/repositories/{done_repo['id']}/predictions", params=params))
    second = envelope(client.get(f"/repositories/{done_repo['id']}/predictions", params=params))

    assert first["total"] == second["total"]
    assert [item["commit_hash"] for item in first["items"]] == [
        item["commit_hash"] for item in second["items"]
    ], "同一查询两次返回的顺序不一致，评审无法稳定复现"


def test_it_184_list_and_detail_agree(client, done_repo, sample_commit):
    """IT-184 跨接口一致：风险列表与提交详情对同一条提交的概率一致。[手写]

    两个页面分属不同接口，若口径不一致，用户在列表看到 0.62、点进详情看到 0.51，
    会直接怀疑系统算错了。抽查一条即可暴露取错模型或取错版本的问题。
    """
    commit_hash = sample_commit["commit_hash"]
    detail = envelope(client.get(f"/commits/{commit_hash}"))
    listed = _find_in_list(client, done_repo["id"], commit_hash)

    assert listed is not None, f"详情返回了 {commit_hash}，列表里却找不到"
    assert abs(float(detail["risk_probability"]) - float(listed["risk_probability"])) < 1e-9, (
        f"列表与详情的概率不一致：{listed['risk_probability']} vs {detail['risk_probability']}"
    )
    assert detail["risk_level"] == listed["risk_level"], "等级判定也不应不一致"
    assert listed["risk_level"] in DEFECT_LABELS


def test_it_185_threshold_only_affects_verdict(client, done_repo, sample_commit):
    """IT-185 阈值语义：调高阈值只改变判定，不改变概率。[手写]

    阈值是「判定线」，不是「分数」。如果调阈值时概率也跟着动，说明实现把判定
    和打分混在了一起——这种做法会让历史结论全部失效，且很难被发现。
    """
    commit_hash = sample_commit["commit_hash"]
    original = _repo(client, done_repo["id"])["threshold"]
    before = _find_in_list(client, done_repo["id"], commit_hash)
    assert before is not None

    # 把阈值推到概率之上（受 1.0 上界约束；概率接近 1 时该条不适用）
    target = min(0.95, float(before["risk_probability"]) + 0.05)
    if target <= float(before["risk_probability"]):
        pytest.skip("该提交概率过高，无法在阈值上界内构造「阈值高于概率」的场景")
    try:
        _set_threshold(client, done_repo["id"], target)
        after = _find_in_list(client, done_repo["id"], commit_hash)
        assert after is not None
        assert abs(float(after["risk_probability"]) - float(before["risk_probability"])) < 1e-9, (
            "调阈值不应改变概率值本身"
        )
        assert after["risk_level"] == "LOW", "阈值高于概率时应判为无缺陷"
    finally:
        _set_threshold(client, done_repo["id"], original)


def test_it_186_pagination_covers_everything(client, done_repo):
    """IT-186 分页完整性：逐页取完，条数等于 total 且无重复。[手写]

    「翻到最后一页」和「把数据取全」是两件事。中间页错位、边界重复会在
    导出和评审清单里造成漏检，而在第一页上看不出任何异常。
    """
    size = 50
    seen: list[str] = []
    page = 1
    total = None
    while True:
        data = envelope(
            client.get(
                f"/repositories/{done_repo['id']}/predictions",
                params={"page": page, "size": size},
            )
        )
        total = data["total"]
        if not data["items"]:
            break
        seen.extend(item["commit_hash"] for item in data["items"])
        if len(seen) >= total:
            break
        page += 1

    assert total is not None and total > 0
    assert len(seen) == total, f"逐页取到 {len(seen)} 条，total 声称 {total} 条"
    assert len(set(seen)) == len(seen), "分页结果出现重复提交"


def test_it_187_other_tenant_repo_returns_404(client, other_client, done_repo):
    """IT-187 越权访问：他人的仓库返回 404，而不是 403。[手写]

    403 等于告诉对方「这个仓库存在，只是你没权限」，配合 id 遍历就能探出
    别人有哪些仓库。按隔离规范应统一 404，让「不存在」与「无权」不可区分。
    """
    repo_id = done_repo["id"]
    mine = client.get(f"/repositories/{repo_id}")
    assert mine.status_code == 200, "本账号应能访问自己的仓库"

    api_error(other_client.get(f"/repositories/{repo_id}"), 404, "REPOSITORY_NOT_FOUND")
    api_error(
        other_client.get(f"/repositories/{repo_id}/predictions"), 404, "REPOSITORY_NOT_FOUND"
    )


def test_it_188_threshold_monotonic(client, done_repo):
    """IT-188 阈值单调性：阈值只升不降时，有缺陷条数不应增加。[手写]

    阈值调高意味着「更宽松」，被判为有缺陷的提交只会变少或不变。若变多，
    说明比较方向写反了——这类错误在小阈值下不一定暴露。
    """
    original = _repo(client, done_repo["id"])["threshold"]

    def defect_total(threshold: float) -> int:
        """按阈值筛 HIGH，读分页外壳里的 total（等级按当前阈值实时判定）。"""
        _set_threshold(client, done_repo["id"], threshold)
        data = envelope(
            client.get(
                f"/repositories/{done_repo['id']}/predictions",
                params={"page": 1, "size": 1, "risk_level": "HIGH"},
            )
        )
        return int(data["total"])

    try:
        low = defect_total(0.3)
        high = defect_total(0.8)
        assert low > 0, "阈值 0.3 时应存在有缺陷提交，否则该用例失去意义"
        assert high <= low, f"阈值从 0.3 提到 0.8，有缺陷数反而从 {low} 增加到 {high}"
    finally:
        _set_threshold(client, done_repo["id"], original)
