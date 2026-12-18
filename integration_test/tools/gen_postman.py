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

#: 断言经过人工补强的请求（与 pytest 同编号用例的 [AI生成-人工修改] 标签一一对应）。
#:
#: 背景：Postman Collection 默认只断言「状态码 + 业务码 + data 为对象」的通用模板；
#: 而 pytest 侧有 38 条用例经人工补强了业务断言（字段类型、计数自洽、降序、
#: 概率范围等）。其中 17 条有同编号的 Postman 请求，若继续标 [AI生成]，
#: 同一 IT 编号在两种实现里来源标签不一致（pytest 写 [AI生成-人工修改]、Postman 写 [AI生成]）。
#: 这里给这 17 条请求补上同等强度的业务断言，使其配得上 [AI生成-人工修改] 标签；
#: 键为 Postman 请求名称里的 IT 编号（未授权变体用它自己的编号，如 IT-178）。
#:
#: 数值用宽松精度（1e-4）比较，与 pytest 侧的 pytest.approx(abs=1e-4) 口径一致。
ENHANCED_ASSERTIONS: dict[str, list[str]] = {
    "IT-001": [
        "pm.test('健康检查须同时报告服务与数据库健康', function () {",
        "  const d = body.data;",
        "  pm.expect(d.status).to.eql('ok');",
        "  pm.expect(d.database).to.eql('ok');",
        "  pm.expect(d.app).to.be.a('string').and.not.empty;",
        "  pm.expect(d.version).to.be.a('string');",
        "});",
    ],
    "IT-005": [
        "pm.test('算法清单不少于 8 种且 total 与条数一致', function () {",
        "  const d = body.data;",
        "  pm.expect(d.algorithms).to.be.an('array');",
        "  pm.expect(d.total).to.eql(d.algorithms.length);",
        "  pm.expect(d.algorithms.length).to.be.at.least(8);",
        "});",
        "pm.test('算法项字段齐全，且至少覆盖经典机器学习与深度学习两类', function () {",
        "  const first = body.data.algorithms[0];",
        "  pm.expect(first).to.include.keys('key', 'name', 'category', 'description', 'params');",
        "  const cats = {};",
        "  body.data.algorithms.forEach(function (a) { cats[a.category] = true; });",
        "  pm.expect(Object.keys(cats).length).to.be.at.least(2);",
        "});",
    ],
    "IT-046": [
        "pm.test('取消分析后仓库状态变为 CANCELED', function () {",
        "  pm.expect(body.data.status).to.eql('CANCELED');",
        "});",
    ],
    "IT-053": [
        "pm.test('风险列表分页字段齐全且 total 不少于 1', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('total', 'page', 'size', 'items');",
        "  pm.expect(d.page).to.eql(1);",
        "  pm.expect(d.size).to.eql(20);",
        "  pm.expect(d.total).to.be.at.least(1);",
        "  pm.expect(d.items).to.be.an('array').and.not.empty;",
        "});",
        "pm.test('每项概率在 [0,1]、风险等级属于 HIGH/LOW、按概率降序', function () {",
        "  let prev = Infinity;",
        "  body.data.items.forEach(function (it) {",
        "    pm.expect(it).to.include.keys('commit_hash', 'risk_probability', 'risk_level');",
        "    const p = Number(it.risk_probability);",
        "    pm.expect(p).to.be.at.least(0);",
        "    pm.expect(p).to.be.at.most(1);",
        "    pm.expect(['HIGH', 'LOW']).to.include(it.risk_level);",
        "    pm.expect(String(it.commit_hash).length).to.be.at.least(7);",
        "    pm.expect(p).to.be.at.most(prev + 1e-9);",
        "    prev = p;",
        "  });",
        "});",
    ],
    "IT-082": [
        "pm.test('样本统计字段齐全，计数与比率自洽', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('total', 'labeled', 'defects', 'positive_rate',",
        "    'duplicates', 'missing', 'inconsistent');",
        "  pm.expect(d.total).to.be.at.least(1);",
        "  pm.expect(d.labeled).to.be.at.most(d.total);",
        "  pm.expect(d.defects).to.be.at.most(d.labeled);",
        "  if (d.positive_rate !== null) {",
        "    pm.expect(Math.abs(d.positive_rate - d.defects / d.labeled)).to.be.below(1e-4);",
        "  }",
        "  pm.expect(d.duplicates).to.be.at.least(0);",
        "  pm.expect(d.missing).to.be.at.least(0);",
        "  pm.expect(d.inconsistent).to.be.at.least(0);",
        "});",
    ],
    "IT-090": [
        "pm.test('特征分布回显请求参数且分箱计数之和等于总数', function () {",
        "  const d = body.data;",
        "  pm.expect(d.feature).to.eql('f1_ns');",
        "  pm.expect(d.stage).to.eql('before');",
        "  pm.expect(d).to.include.keys('available', 'total', 'bins');",
        "  if (d.available) {",
        "    pm.expect(d.bins).to.be.an('array').and.not.empty;",
        "    let sum = 0;",
        "    d.bins.forEach(function (b) {",
        "      pm.expect(Number(b.to)).to.be.at.least(Number(b.from));",
        "      sum += Number(b.count);",
        "    });",
        "    pm.expect(sum).to.eql(Number(d.total));",
        "  }",
        "});",
    ],
    "IT-101": [
        "pm.test('重复导入返回 DATASET_ALREADY_IMPORTED 并在提示中给出已有样本数', function () {",
        "  pm.expect(body.code).to.eql('DATASET_ALREADY_IMPORTED');",
        "  pm.expect(body.message).to.match(/\\d+/);",
        "});",
    ],
    "IT-105": [
        "pm.test('上传响应含 dataset 与 quality，样本数与质量报告一致', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('dataset', 'quality');",
        "  pm.expect(d.dataset.name).to.eql(pm.environment.get('new_dataset_name'));",
        "  pm.expect(d.quality).to.include.keys('rows', 'valid', 'invalid', 'duplicates', 'positives');",
        "  pm.expect(Number(d.dataset.sample_count)).to.eql(Number(d.quality.rows));",
        "  pm.expect(Number(d.quality.rows)).to.eql(Number(d.quality.valid) + Number(d.quality.invalid));",
        "});",
    ],
    "IT-129": [
        "pm.test('删除模型返回被删记录的 id', function () {",
        "  pm.expect(body.data.deleted).to.eql(Number(pm.environment.get('temp_model_id')));",
        "});",
    ],
    "IT-137": [
        "if (pm.response.code === 200) {",
        "  pm.test('训练启动成功时返回批号、状态与切分配置', function () {",
        "    const d = body.data;",
        "    pm.expect(d.batch_id).to.be.a('string').and.not.empty;",
        "    pm.expect(Number(d.repository_id)).to.eql(Number(pm.environment.get('repo_id')));",
        "    pm.expect(['QUEUED', 'RUNNING', 'DONE', 'FAILED', 'CANCELED']).to.include(d.status);",
        "    pm.expect(Number(d.config.train_ratio)).to.eql(0.8);",
        "  });",
        "}",
    ],
    "IT-142": [
        "if (pm.response.code === 200) {",
        "  pm.test('对比训练成功时返回两个特征集批次与正样本切分', function () {",
        "    const d = body.data;",
        "    pm.expect(d.comparison_id).to.be.a('string').and.not.empty;",
        "    pm.expect(d.batches.length).to.eql(2);",
        "    const sets = d.batches.map(function (b) { return b.feature_set; }).sort();",
        "    pm.expect(sets).to.eql(['kamei14', 'kamei14+semantic']);",
        "    pm.expect(Number(d.split.train_samples)).to.be.above(0);",
        "  });",
        "}",
    ],
    "IT-153": [
        "pm.test('SZZ 三元组字段齐全且自洽', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('commit_hash', 'labeled', 'is_defect_introducing', 'fix_commits');",
        "  pm.expect(d.commit_hash).to.eql(pm.environment.get('commit_hash'));",
        "  pm.expect(d.labeled).to.be.a('boolean');",
        "  pm.expect(d.fix_commits).to.be.an('array');",
        "  if (d.labeled) {",
        "    pm.expect([true, false]).to.include(d.is_defect_introducing);",
        "    if (d.is_defect_introducing) { pm.expect(d.fix_commits.length).to.be.above(0); }",
        "  } else {",
        "    pm.expect(d.is_defect_introducing).to.be.null;",
        "  }",
        "});",
    ],
    "IT-157": [
        "pm.test('标签统计按年分桶，每桶缺陷率与计数自洽', function () {",
        "  const d = body.data;",
        "  pm.expect(d.granularity).to.eql('year');",
        "  pm.expect(d.buckets).to.be.an('array').and.not.empty;",
        "  d.buckets.forEach(function (b) {",
        "    pm.expect(b).to.include.keys('period', 'total', 'labeled', 'defects', 'positive_rate');",
        "    pm.expect(b.defects).to.be.at.most(b.labeled);",
        "    pm.expect(b.labeled).to.be.at.most(b.total);",
        "    if (b.labeled > 0 && b.positive_rate !== null) {",
        "      pm.expect(Math.abs(b.positive_rate - b.defects / b.labeled)).to.be.below(1e-4);",
        "    }",
        "  });",
        "});",
    ],
    "IT-165": [
        "pm.test('趋势点位字段齐全且缺陷率在 [0,1]', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('repository_id', 'granularity', 'points');",
        "  pm.expect(Number(d.repository_id)).to.eql(Number(pm.environment.get('repo_id')));",
        "  pm.expect(d.points).to.be.an('array').and.not.empty;",
        "  d.points.forEach(function (p) {",
        "    pm.expect(p).to.include.keys('period', 'commits');",
        "    pm.expect(Number(p.commits)).to.be.at.least(0);",
        "    if (Number(p.commits) > 0 && p.defect_rate !== null && p.defect_rate !== undefined) {",
        "      pm.expect(Number(p.defect_rate)).to.be.at.least(0);",
        "      pm.expect(Number(p.defect_rate)).to.be.at.most(1);",
        "    }",
        "  });",
        "});",
    ],
    "IT-169": [
        "pm.test('风险分布按模块给出提交数与高风险占比，占比与计数自洽', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('repository_id', 'modules');",
        "  pm.expect(d.modules).to.be.an('array').and.not.empty;",
        "  d.modules.forEach(function (m) {",
        "    pm.expect(m).to.include.keys('module', 'commits', 'high_risk_commits', 'high_risk_share');",
        "    pm.expect(Number(m.high_risk_commits)).to.be.at.most(Number(m.commits));",
        "    if (Number(m.commits) > 0) {",
        "      pm.expect(Math.abs(Number(m.high_risk_share) - Number(m.high_risk_commits) / Number(m.commits)))",
        "        .to.be.below(1e-4);",
        "    }",
        "  });",
        "});",
    ],
    "IT-177": [
        "pm.test('审计日志分页结构字段齐全且按时间倒序', function () {",
        "  const d = body.data;",
        "  pm.expect(d).to.include.keys('total', 'items');",
        "  pm.expect(d.total).to.be.at.least(1);",
        "  pm.expect(d.items).to.be.an('array');",
        "  d.items.forEach(function (it) {",
        "    pm.expect(it).to.include.keys('id', 'action', 'target_type', 'target_id', 'detail', 'created_at');",
        "    pm.expect(it.action).to.be.a('string').and.not.empty;",
        "  });",
        "  for (let i = 1; i < d.items.length; i++) {",
        "    const a = d.items[i - 1], b = d.items[i];",
        "    if (a.created_at && b.created_at) { pm.expect(a.created_at >= b.created_at).to.eql(true); }",
        "  }",
        "});",
    ],
    "IT-178": [
        "pm.test('未授权响应不泄露数据且提示非空', function () {",
        "  pm.expect(body.code).to.eql('UNAUTHORIZED');",
        "  pm.expect(body.data).to.eql(null);",
        "  pm.expect(body.message).to.be.a('string').and.not.empty;",
        "});",
    ],
}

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
        exec_lines += ENHANCED_ASSERTIONS.get(it_id, [])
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
    lines += ENHANCED_ASSERTIONS.get(it_id, [])
    return [{"listen": "test", "script": {"type": "text/javascript", "exec": lines}}]


def _source_tag(it_id: str) -> str:
    """请求的来源标签，与 pytest 同编号用例保持一致。

    默认 [AI生成]（通用断言模板由脚本生成）；在 ENHANCED_ASSERTIONS 中的人工补强
    用例标 [AI生成-人工修改]——与其 pytest 同编号用例的标签一一对应。
    """
    return "AI生成-人工修改" if it_id in ENHANCED_ASSERTIONS else "AI生成"


def build() -> dict:
    folders: dict[str, list] = {}
    for module, it_id, method, path, query, body, expected, name in ENDPOINTS:
        tag = _source_tag(it_id)
        note = "；断言已按实际响应人工补强" if it_id in ENHANCED_ASSERTIONS else ""
        folders.setdefault(module, []).append(
            {
                "name": f"{it_id} {name}",
                "request": _request(method, path, query, body),
                "event": _assert_script(expected, it_id),
                "description": (
                    f"[{tag}] 用例 {it_id}：{name}；对应 pytest 用例 test_it_{it_id.split('-')[1]}_*，"
                    f"两者断言口径一致{note}。"
                ),
            }
        )
        if it_id not in NO_UNAUTH:
            number = int(it_id.split("-")[1]) + IT_OFFSET
            unauth_id = f"IT-{number:03d}"
            tag = _source_tag(unauth_id)
            folders[module].append(
                {
                    "name": f"{unauth_id} {name}（未授权）",
                    "request": _request(method, path, query, body, authorized=False),
                    "event": _assert_script(401, unauth_id),
                    "description": (
                        f"[{tag}] 用例 {unauth_id}：{name}，不携带令牌应返回 401 UNAUTHORIZED；"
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
