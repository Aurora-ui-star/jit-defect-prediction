"""IT-005~IT-008 算法清单端点。

# === AI 辅助说明 ===
# 本文件共 4 条测试用例
# [AI生成]：3 条
# [AI生成-人工修改]：1 条（「至少两类、不少于 8 种」的类别约束按项目要求复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_algorithms_01.docx
"""

from __future__ import annotations

from conftest import api_error, envelope


def test_it_005_algorithms_normal(client):
    """IT-005 算法清单：返回 8 种算法，且同时覆盖经典机器学习与深度学习两类。[AI生成-人工修改]"""
    response = client.get("/algorithms")

    assert response.status_code == 200
    data = envelope(response)

    assert set(data) >= {"total", "algorithms"}, f"字段不足：{sorted(data)}"
    algorithms = data["algorithms"]
    assert data["total"] == len(algorithms)
    assert len(algorithms) >= 8, f"项目要求不少于 8 种模型，实际 {len(algorithms)}"

    first = algorithms[0]
    assert set(first) >= {"key", "name", "category", "description", "params"}, (
        f"算法项字段不足：{sorted(first)}"
    )
    assert isinstance(first["key"], str) and first["key"].strip()
    assert isinstance(first["params"], list)

    # 业务断言：课程要求「至少 2 类（经典机器学习 + 深度学习）」
    categories = {item["category"] for item in algorithms}
    assert {"classic", "deep"} <= categories, f"未覆盖两类模型：{sorted(categories)}"
    keys = {item["key"] for item in algorithms}
    assert {"logistic", "random_forest", "xgboost"} <= keys, f"缺少经典模型：{sorted(keys)}"
    assert {"dnn", "lstm", "cnn", "transformer"} <= keys, f"缺少深度模型：{sorted(keys)}"


def test_it_006_algorithms_missing_auth(anon):
    """IT-006 算法清单：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/algorithms"), 401, "UNAUTHORIZED")


def test_it_007_algorithms_invalid_token(anon):
    """IT-007 算法清单：伪造令牌返回 401，不退化为匿名访问。[AI生成]"""
    api_error(
        anon.get("/algorithms", headers={"Authorization": "Bearer forged.token.value"}),
        401,
        "UNAUTHORIZED",
    )


def test_it_008_algorithms_boundary_param_schema(client):
    """IT-008 算法清单（边界）：无关查询参数被忽略，且每种算法的参数结构完整。[AI生成]"""
    response = client.get("/algorithms", params={"unknown": "abc", "page": 1})

    assert response.status_code == 200
    data = envelope(response)
    assert data["total"] == len(data["algorithms"]) >= 8

    with_params = [item for item in data["algorithms"] if item["params"]]
    assert with_params, "至少应有算法带可调参数，否则训练页无法生成参数输入"
    for algorithm in with_params:
        for param in algorithm["params"]:
            assert set(param) >= {"key", "name", "type", "default"}, f"参数结构不足：{param}"
            assert isinstance(param["key"], str) and param["key"]
            assert param["type"] in {"int", "float", "bool", "str"}, f"参数类型越界：{param['type']}"
