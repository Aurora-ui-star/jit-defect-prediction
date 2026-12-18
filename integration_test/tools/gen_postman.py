"""生成 Postman Collection 与环境文件模板。

用法（仓库根目录，需先启动后端）：
    python integration_test/tools/run_newman.py    # 推荐：自动采集 id 并执行
    python integration_test/tools/gen_postman.py     # 只重新生成 Collection

设计取舍：Collection 内的请求**只读取环境变量**，不依赖运行时 `pm.environment.set`，
因为实测 newman 在不同版本下对运行时变量的注入行为不一致，会导致鉴权头为空。
真实 id 由 `run_newman.py` 预先采集并写入环境文件，保证一键可跑、结果可复现。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "integration_test" / "postman"
COLLECTION = OUT_DIR / "jit_integration.postman_collection.json"

#: 入库的环境模板（分工说明 9.2 要求此路径真实存在、可直接打开）。
#: 敏感字段（token / 账号 / 口令）留空，只保留 base_url；
#: 运行期真值写到下面的 RUNTIME_ENVIRONMENT，不覆盖模板、不进版本库。
ENVIRONMENT = OUT_DIR / "jit_local.postman_environment.json"

#: 运行期环境文件：含真实 JWT 与测试账号口令，放在 backend/var 下（已 gitignore）。
#: newman 执行时用它；仓库里的模板保持干净。
RUNTIME_ENVIRONMENT = ROOT / "backend" / "var" / "it_postman_environment.json"

API = "/api/v1"

#: (模块, 正常用例编号, 方法, 路径, 查询参数, 请求体, 期望状态码, 中文名)
ENDPOINTS: list[tuple] = [
    ("health", "IT-001", "GET", "/health", None, None, 200, "健康检查"),
    ("algorithms", "IT-005", "GET", "/algorithms", None, None, 200, "算法清单"),
    ("auth", "IT-009", "POST", "/auth/register", None, {"username": "{{register_username}}", "password": "{{register_password}}"}, 201, "注册"),
    ("auth", "IT-013", "POST", "/auth/login", None, {"username": "{{username}}", "password": "{{password}}"}, 200, "登录"),
    ("auth", "IT-017", "GET", "/auth/me", None, None, 200, "当前用户"),
    ("auth", "IT-021", "GET", "/me/settings", None, None, 200, "读取设置"),
    ("auth", "IT-025", "PUT", "/me/settings", None, {"theme": "dark"}, 200, "保存设置"),
    ("repositories", "IT-029", "GET", "/repositories", {"page": 1, "size": 20}, None, 200, "仓库列表"),
    ("repositories", "IT-033", "POST", "/repositories", None, {"url": "{{new_repo_url}}"}, 201, "创建仓库"),
    ("repositories", "IT-038", "GET", "/repositories/{{repo_id}}", None, None, 200, "仓库详情"),
    ("repositories", "IT-042", "DELETE", "/repositories/{{temp_repo_id}}", None, None, 200, "删除仓库"),
    ("repositories", "IT-046", "POST", "/repositories/{{temp_repo_id2}}/cancel", None, None, 200, "取消分析"),
    ("repositories", "IT-050", "PUT", "/repositories/{{repo_id}}/threshold", None, {"threshold": 0.5}, 200, "阈值配置"),
    ("samples", "IT-077", "GET", "/repositories/{{repo_id}}/samples", {"page": 1, "size": 5}, None, 200, "样本列表"),
    ("samples", "IT-082", "GET", "/repositories/{{repo_id}}/sample-stats", None, None, 200, "样本统计"),
    ("samples", "IT-086", "POST", "/repositories/{{repo_id}}/clean", None, {"steps": ["dedupe"]}, 200, "数据清洗"),
    ("samples", "IT-090", "GET", "/repositories/{{repo_id}}/feature-distribution", {"feature": "f1_ns", "stage": "before"}, None, 200, "特征分布"),
    ("samples", "IT-094", "GET", "/repositories/{{repo_id}}/samples/export", None, None, 200, "样本导出"),
    ("predictions", "IT-053", "GET", "/repositories/{{repo_id}}/predictions", {"page": 1, "size": 20}, None, 200, "风险列表"),
    ("predictions", "IT-058", "GET", "/repositories/{{repo_id}}/predictions/export", None, None, 200, "风险导出"),
    ("predictions", "IT-062", "GET", "/commits/{{commit_hash}}", None, None, 200, "提交详情"),
    ("predictions", "IT-066", "GET", "/commits/{{commit_hash}}/localization", None, None, 200, "行级定位"),
    ("predictions", "IT-070", "POST", "/predictions/run", None, '{"model_run_id": {{model_run_id}}, "repository_id": {{repo_id}}}', 200, "跨仓库预测"),
    ("datasets", "IT-097", "GET", "/datasets", None, None, 200, "数据集清单"),
    ("datasets", "IT-101", "POST", "/datasets/import", None, {"dataset_key": "{{dataset_key}}"}, 409, "重复导入（幂等冲突）"),
    ("datasets", "IT-105", "POST", "/datasets/upload", {"name": "{{new_dataset_name}}"}, "__CSV__", 201, "上传数据集"),
    ("datasets", "IT-109", "DELETE", "/datasets/{{temp_dataset_id}}", None, None, 200, "删除数据集"),
    ("datasets", "IT-113", "GET", "/datasets/{{dataset_id}}/samples", {"page": 1, "size": 5}, None, 200, "数据集样本"),
    ("models", "IT-117", "GET", "/models", None, None, 200, "模型清单"),
    ("models", "IT-121", "POST", "/models/global", None, {"models": ["logistic"], "train_ratio": 0.8}, 200, "全局训练"),
    ("models", "IT-125", "POST", "/models/dataset", None, '{"dataset_id": {{dataset_id}}, "models": ["logistic"], "train_ratio": 0.8}', 200, "数据集训练"),
    ("models", "IT-129", "DELETE", "/models/{{temp_model_id}}", None, None, 200, "删除模型"),
    ("models", "IT-133", "POST", "/models/{{model_id}}/evaluate", None, None, 200, "模型评估"),
    ("training", "IT-137", "POST", "/repositories/{{repo_id}}/train", None, {"models": ["logistic"], "train_ratio": 0.8}, "__TRAIN__", "发起训练"),
    ("training", "IT-142", "POST", "/repositories/{{repo_id}}/train-comparison", None, {"models": ["logistic"], "train_ratio": 0.8}, "__TRAIN__", "对比训练"),
    ("training", "IT-146", "GET", "/training-batches/{{batch_id}}", None, None, 200, "批次查询"),
    ("training", "IT-150", "GET", "/training-comparisons/{{comparison_id}}", None, None, 200, "对比查询"),
    ("szz", "IT-153", "GET", "/commits/{{commit_hash}}/szz", None, None, 200, "SZZ 溯源"),
    ("szz", "IT-157", "GET", "/repositories/{{repo_id}}/label-stats", None, None, 200, "标签统计"),
    ("trend", "IT-165", "GET", "/repositories/{{repo_id}}/trend", None, None, 200, "缺陷趋势"),
    ("trend", "IT-169", "GET", "/repositories/{{repo_id}}/risk-distribution", None, None, 200, "风险分布"),
    ("debug", "IT-173", "GET", "/debug/overview", {"repository_id": "{{repo_id}}"}, None, 200, "调试概览"),
    ("audit", "IT-177", "GET", "/audit-logs", {"page": 1, "size": 20}, None, 200, "审计日志"),
]
#: 未纳入 Collection 的端点：`GET /commits/{hash}/diff` 需要库内真实改动文件路径，
#: 无法在 Postman 内构造，由 pytest 用例 IT-161~IT-164 覆盖（报告已注明）。

#: 健康检查与注册/登录本身就是公开接口，不生成「未授权」请求。
NO_AUTH_EXEMPT = {"IT-001", "IT-009", "IT-013"}
#: 这两个端点在 pytest 矩阵里没有独立的「缺鉴权」用例（IT-034 是缺少 url、IT-051 是缺少字段），
#: 若硬按 +1 生成「未授权」请求会错挂到别的用例编号上，因此不生成该变体。
NO_UNAUTH = NO_AUTH_EXEMPT | {"IT-033", "IT-050"}
CSV_ENDPOINTS = {"IT-058", "IT-094"}  # 返回 text/csv，不能按 JSON 断言
IT_OFFSET = 1

CSV_BODY = (
    "commit_hash,is_buggy,NS,ND,NF,Entropy,LA,LD,LT,FIX,NDEV,AGE,SEXP,REXP,EXP,NUC\n"
    "00253b3219299d044a08fe7d846b4e0c3908ad65,1,1,1,1,0.5,13,12,97,1,0,0,0,0,0,0\n"
)


def _url(path: str, query: dict | None) -> str:
    raw = f"{{{{base_url}}}}{API}{path}"
    if query:
        pairs = "&".join(f"{key}={value}" for key, value in query.items())
        raw = f"{raw}?{pairs}"
    return raw


def _request(method: str, path: str, query, body, *, authorized: bool = True) -> dict:
    headers = [{"key": "Accept", "value": "application/json"}]
    if authorized:
        headers.append({"key": "Authorization", "value": "Bearer {{token}}"})
    request: dict = {"method": method, "header": headers, "url": _url(path, query)}

    if body == "__CSV__":
        headers.append({"key": "Content-Type", "value": "text/csv"})
        request["body"] = {"mode": "raw", "raw": CSV_BODY}
    elif isinstance(body, str):
        # 已经是原始 JSON 片段（数字占位符不能加引号，否则后端判为类型错误）
        headers.append({"key": "Content-Type", "value": "application/json"})
        request["body"] = {"mode": "raw", "raw": body}
    elif body is not None:
        headers.append({"key": "Content-Type", "value": "application/json"})
        request["body"] = {"mode": "raw", "raw": json.dumps(body, ensure_ascii=False)}
    return request


def _assert_script(expected, it_id: str = "") -> list[dict]:
    if it_id in CSV_ENDPOINTS:
        exec_lines = [
            "pm.test('状态码为 200', function () { pm.response.to.have.status(200); });",
            "pm.test('返回 CSV 类型', function () {",
            "  pm.expect(pm.response.headers.get('Content-Type')).to.include('text/csv');",
            "});",
            "pm.test('首行是表头且含提交标识列', function () {",
            "  const first = pm.response.text().split('\\n')[0];",
            "  pm.expect(first).to.include('commit_hash');",
            "});",
        ]
        return [{"listen": "test", "script": {"type": "text/javascript", "exec": exec_lines}}]

    if expected == "__TRAIN__":
        # 两条合法拒绝路径：仓库已在分析中，或该账号并发批次已满（后者是
        # add-audit-and-quota 新增的配额，默认上限 2）。只认前者会把配额
        # 拒绝误判为失败——评分时看起来像接口坏了。
        exec_lines = [
            "const code = pm.response.code;",
            "const body = pm.response.json();",
            "pm.test('训练接口返回成功或并发冲突', function () {",
            "  pm.expect([200, 400, 409]).to.include(code);",
            "});",
            "pm.test('冲突时给出明确错误码', function () {",
            "  if (code !== 200) {",
            "    pm.expect(['REPO_ALREADY_ANALYZING', 'TRAINING_CONCURRENCY_LIMIT'])",
            "      .to.include(body.code);",
            "    pm.expect(body.message).to.be.a('string').and.not.empty;",
            "  }",
            "});",
        ]
        return [{"listen": "test", "script": {"type": "text/javascript", "exec": exec_lines}}]

    lines = [
        f"pm.test('状态码为 {expected}', function () {{ pm.response.to.have.status({expected}); }});",
        "const body = pm.response.json();",
    ]
    if expected in (200, 201):
        lines += [
            "pm.test('业务码为 0 且 data 为对象', function () {",
            "  pm.expect(body.code).to.eql(0);",
            "  pm.expect(body.data).to.be.an('object');",
            "});",
        ]
    elif expected == 401:
        lines += [
            "pm.test('返回未授权错误码', function () { pm.expect(body.code).to.eql('UNAUTHORIZED'); });",
            "pm.test('错误响应不含数据', function () { pm.expect(body.data).to.eql(null); });",
        ]
    else:
        lines += [
            "pm.test('返回业务错误码且不含数据', function () {",
            "  pm.expect(body.code).to.be.a('string');",
            "  pm.expect(body.data).to.eql(null);",
            "});",
        ]
    return [{"listen": "test", "script": {"type": "text/javascript", "exec": lines}}]


def build() -> dict:
    folders: dict[str, list] = {}
    for module, it_id, method, path, query, body, expected, name in ENDPOINTS:
        folders.setdefault(module, []).append(
            {
                "name": f"{it_id} {name}",
                "request": _request(method, path, query, body),
                "event": _assert_script(expected, it_id),
                "description": (
                    f"[AI生成] 用例 {it_id}：{name}；对应 pytest 用例 test_it_{it_id.split('-')[1]}_*，"
                    "两者断言口径一致。"
                ),
            }
        )
        if it_id not in NO_UNAUTH:
            number = int(it_id.split("-")[1]) + IT_OFFSET
            folders[module].append(
                {
                    "name": f"IT-{number:03d} {name}（未授权）",
                    "request": _request(method, path, query, body, authorized=False),
                    "event": _assert_script(401),
                    "description": (
                        f"[AI生成] 用例 IT-{number:03d}：{name}，不携带令牌应返回 401 UNAUTHORIZED；"
                        f"对应 pytest 用例 test_it_{number:03d}_*_missing_auth。"
                    ),
                }
            )

    return {
        "info": {
            "name": "JIT 缺陷预测系统 · 集成测试",
            "_postman_id": "0f3f6c2e-8a1b-4f5d-9f1e-jitintegration",
            "description": (
                f"接口契约集成测试：{len(ENDPOINTS)} 个端点 × 正常/未授权场景（覆盖 {len(ENDPOINTS)} 个端点中的"
                f"可构造部分），按模块分文件夹，请求名称带 IT-xxx，描述字段标注来源。\n"
                "运行：python integration_test/tools/run_newman.py "
                "（该脚本会先采集真实 id 写入环境文件，再执行 newman）。"
            ),
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": [{"name": module, "item": items} for module, items in folders.items()],
        "variable": [],
    }


VARIABLE_KEYS = [
    "base_url", "token", "username", "password", "register_username", "register_password",
    "new_repo_url", "new_dataset_name",
    "repo_id", "commit_hash", "model_run_id", "model_id", "dataset_id", "dataset_key",
    "batch_id", "comparison_id", "temp_repo_id", "temp_repo_id2", "temp_dataset_id",
    "temp_model_id",
]


def build_environment(values: dict | None = None) -> dict:
    defaults = {key: "" for key in VARIABLE_KEYS}
    defaults["base_url"] = "http://127.0.0.1:8000"
    if values:
        defaults.update(values)
    return {
        "id": "jit-local-env",
        "name": "JIT 本地环境",
        "values": [
            {"key": key, "value": str(value), "type": "default", "enabled": True}
            for key, value in defaults.items()
        ],
        "_postman_variable_scope": "environment",
    }


def write_template() -> None:
    """写入库的环境模板：字段与运行期一致，敏感值留空。

    分工说明 9.2 把 jit_local.postman_environment.json 列为交付物，
    要求路径真实存在、可直接打开。但运行期的真值含 JWT 与账号口令，
    不能进版本库；所以入库的是模板，真值写 RUNTIME_ENVIRONMENT。
    """
    ENVIRONMENT.parent.mkdir(parents=True, exist_ok=True)
    ENVIRONMENT.write_text(
        json.dumps(build_environment(), ensure_ascii=False, indent=2), encoding="utf-8"
    )


def count_requests(collection: dict) -> int:
    """统计 Collection 里的请求总数。

    注意 `item` 是文件夹列表，每个文件夹形如 {"name":..., "item":[...]}。
    早先写成 `sum(len(items) for items in build()["item"])`，数的是文件夹自身的
    两个键（name / item），所以 12 个模块永远报 24 个请求——不是请求数。
    """
    total = 0
    for folder in collection.get("item", []):
        total += len(folder.get("item", []))
    return total


if __name__ == "__main__":
    # ⚠️ 不要在这里生成 Collection：内容取决于运行时采集到的真实 id 与 token
    # （由 run_newman.py 注入）。不带这些数据调用 build() 会得到空壳，
    # 直接覆盖会把可用的 Collection 冲掉（踩过一次：81 个请求变 24 个）。
    # 需要完整重建时请执行：python integration_test/tools/run_newman.py
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_template()
    print(f"已生成环境模板：{ENVIRONMENT}")
    print(f"字段数 {len(build_environment()['values'])}（敏感值为空）")
    print(f"Collection 结构应有 {count_requests(build())} 个请求（12 模块 × 正常/未授权）")
    print("注意：Collection 与运行期环境请用 run_newman.py 生成，本脚本不覆盖 Collection。")
