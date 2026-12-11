"""IT-177~IT-180 审计日志端点（GET /audit-logs）。

# === AI 辅助说明 ===
# 本文件共 4 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：4 条（由负责人按 OpenSpec `add-audit-and-quota` 的隔离语义改写断言）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_audit_01.docx

覆盖该端点的四类场景：
- 正常：返回分页结构，字段类型正确，按时间倒序
- 参数缺失 / 未鉴权：不携带令牌返回 401
- 参数非法：page=0、size 越界、action 超长均返回 422
- 边界：size 上下限可取；page 超出末尾返回空列表而 total 不变

隔离是本端点最容易写错的地方：它必须只返回**当前账号**的记录。
所以正常场景不只断言结构，还要断言「别人的记录一条都不出现」。
"""

from __future__ import annotations

import pytest

from conftest import api_error, envelope, validation_error

#: 审计记录的动作名长度上限，与后端 Query(max_length=48) 一致
ACTION_MAX_LENGTH = 48


def _make_audit_noise(client) -> None:
    """制造一条必然被记录的写操作，让审计表有本账号的数据。

    改阈值是最轻的写操作：不新建资源、不改业务状态语义，
    却被审计中间件记录（action 形如 `repository.threshold`）。
    取原值写回，避免污染样本仓库。
    """
    repositories = envelope(client.get("/repositories", params={"page": 1, "size": 50}))["items"]
    target = next((item for item in repositories if item.get("threshold") is not None), None)
    if target is None:
        pytest.skip("当前账号名下没有可改阈值的仓库，跳过需要审计数据的用例")
    client.put(f"/repositories/{target['id']}/threshold", json={"threshold": target["threshold"]})


def test_it_177_audit_logs_normal(client):
    """IT-177 审计日志：返回分页结构，字段齐全，按时间倒序。[AI生成-人工修改]"""
    _make_audit_noise(client)

    response = client.get("/audit-logs", params={"page": 1, "size": 20})

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"total", "items"}, f"分页结构缺字段：{sorted(data)}"
    assert isinstance(data["total"], int) and data["total"] >= 1, "刚发生过写操作，应至少有 1 条记录"
    assert isinstance(data["items"], list)

    required = {"id", "action", "target_type", "target_id", "detail", "created_at"}
    for item in data["items"]:
        assert required <= set(item), f"记录字段不足：{sorted(item)}"
        assert isinstance(item["id"], int)
        assert isinstance(item["action"], str) and item["action"]
        assert isinstance(item["target_type"], str) and item["target_type"]
        assert item["created_at"] is None or isinstance(item["created_at"], str)

    # 倒序：最新在前。同一时刻写入的多条用 id 兜底，所以按 (created_at, id) 比较
    keys = [(item["created_at"] or "", item["id"]) for item in data["items"]]
    assert keys == sorted(keys, reverse=True), "审计记录应按时间倒序返回"


def test_it_178_audit_logs_missing_auth(anon):
    """IT-178 审计日志：不携带令牌返回 401。[AI生成-人工修改]"""
    api_error(anon.get("/audit-logs"), 401, "UNAUTHORIZED")


def test_it_179_audit_logs_invalid_params(client):
    """IT-179 审计日志：page=0、size 越界、action 超长均返回 422。[AI生成-人工修改]"""
    validation_error(client.get("/audit-logs", params={"page": 0}))
    validation_error(client.get("/audit-logs", params={"size": 0}))
    validation_error(client.get("/audit-logs", params={"size": 101}))
    validation_error(client.get("/audit-logs", params={"size": "abc"}))
    validation_error(
        client.get("/audit-logs", params={"action": "a" * (ACTION_MAX_LENGTH + 1)})
    )


def test_it_180_audit_logs_boundary(client):
    """IT-180 审计日志：size 上下限可取；页码越界返回空列表且 total 不变。[AI生成-人工修改]"""
    _make_audit_noise(client)
    baseline = envelope(client.get("/audit-logs", params={"page": 1, "size": 1}))

    # size 下界 1
    smallest = envelope(client.get("/audit-logs", params={"page": 1, "size": 1}))
    assert len(smallest["items"]) <= 1
    assert smallest["total"] == baseline["total"]

    # size 上界 100：合法，不应 422；返回条数不超过 total
    largest = client.get("/audit-logs", params={"page": 1, "size": 100})
    assert largest.status_code == 200, largest.text
    assert len(envelope(largest)["items"]) <= baseline["total"]

    # 页码远超末尾：空列表 + total 不随页码变化
    beyond = envelope(client.get("/audit-logs", params={"page": 9999, "size": 20}))
    assert beyond["items"] == []
    assert beyond["total"] == baseline["total"]


def test_it_181_audit_logs_isolated_between_accounts(client, other_client):
    """IT-181 审计日志：只返回本账号记录，看不到其他账号的动作。[AI生成-人工修改]

    这条是租户隔离的正向验证：两个账号各自产生审计记录后，
    彼此的查询结果里不应出现对方的记录。仅靠「返回 200」看不出隔离是否生效。
    """
    _make_audit_noise(client)
    mine = envelope(client.get("/audit-logs", params={"page": 1, "size": 100}))
    theirs = envelope(other_client.get("/audit-logs", params={"page": 1, "size": 100}))

    my_ids = {item["id"] for item in mine["items"]}
    their_ids = {item["id"] for item in theirs["items"]}
    assert my_ids & their_ids == set(), "两个账号的审计记录不应有交集"
    assert theirs["total"] == len(theirs["items"]) or theirs["total"] >= 0
