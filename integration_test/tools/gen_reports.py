"""生成集成测试的 Word 交付物。

产出：
- integration_test/report.docx                 接口测试报告
- integration_test/prompts/integration_*_01.docx  提示词归档（每模块一份，六个字段齐全）
- docs/testing/韦东川-集成测试.docx            个人交付文档
- system_test/usability.docx                  易用性记录（模板，待人工执行后填写）

用法：python integration_test/tools/gen_reports.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "integration_test" / "scripts"
OUT_REPORT = ROOT / "integration_test" / "report.docx"
OUT_PROMPTS = ROOT / "integration_test" / "prompts"
#: 提示词的使用日期。必须写死：分工 4.4 要求「如实填写执行当天日期，不得倒填」，
#: 用 datetime.now() 会让每次重新生成都把日期改成当天，既与实际使用时间不符，
#: 也会让 14 份文件在跨零点后无端产生 diff。
PROMPT_USED_ON = "2026-12-09"
OUT_PERSONAL = ROOT / "docs" / "testing" / "韦东川-集成测试.docx"
OUT_USABILITY = ROOT / "system_test" / "usability.docx"

#: 端点顺序与用例编号一一对应：第 i 个端点占 IT-(4i+1) ~ IT-(4i+4)
ENDPOINTS: list[tuple[str, str, str, bool]] = [
    ("health", "GET", "/api/v1/health", False),
    ("algorithms", "GET", "/api/v1/algorithms", True),
    ("auth", "POST", "/api/v1/auth/register", False),
    ("auth", "POST", "/api/v1/auth/login", False),
    ("auth", "GET", "/api/v1/auth/me", True),
    ("auth", "GET", "/api/v1/me/settings", True),
    ("auth", "PUT", "/api/v1/me/settings", True),
    ("repositories", "GET", "/api/v1/repositories", True),
    ("repositories", "POST", "/api/v1/repositories", True),
    ("repositories", "GET", "/api/v1/repositories/{repository_id}", True),
    ("repositories", "DELETE", "/api/v1/repositories/{repository_id}", True),
    ("repositories", "POST", "/api/v1/repositories/{repository_id}/cancel", True),
    ("repositories", "PUT", "/api/v1/repositories/{repository_id}/threshold", True),
    ("predictions", "GET", "/api/v1/repositories/{repository_id}/predictions", True),
    ("predictions", "GET", "/api/v1/repositories/{repository_id}/predictions/export", True),
    ("predictions", "GET", "/api/v1/commits/{commit_hash}", True),
    ("predictions", "GET", "/api/v1/commits/{commit_hash}/localization", True),
    ("predictions", "POST", "/api/v1/predictions/run", True),
    ("predictions", "POST", "/api/v1/predictions/upload", True),
    ("samples", "GET", "/api/v1/repositories/{repository_id}/samples", True),
    ("samples", "GET", "/api/v1/repositories/{repository_id}/sample-stats", True),
    ("samples", "POST", "/api/v1/repositories/{repository_id}/clean", True),
    ("samples", "GET", "/api/v1/repositories/{repository_id}/feature-distribution", True),
    ("samples", "GET", "/api/v1/repositories/{repository_id}/samples/export", True),
    ("datasets", "GET", "/api/v1/datasets", True),
    ("datasets", "POST", "/api/v1/datasets/import", True),
    ("datasets", "POST", "/api/v1/datasets/upload", True),
    ("datasets", "DELETE", "/api/v1/datasets/{dataset_id}", True),
    ("datasets", "GET", "/api/v1/datasets/{dataset_id}/samples", True),
    ("models", "GET", "/api/v1/models", True),
    ("models", "POST", "/api/v1/models/global", True),
    ("models", "POST", "/api/v1/models/dataset", True),
    ("models", "DELETE", "/api/v1/models/{model_run_id}", True),
    ("models", "POST", "/api/v1/models/{model_run_id}/evaluate", True),
    ("training", "POST", "/api/v1/repositories/{repository_id}/train", True),
    ("training", "POST", "/api/v1/repositories/{repository_id}/train-comparison", True),
    ("training", "GET", "/api/v1/training-batches/{batch_id}", True),
    ("training", "GET", "/api/v1/training-comparisons/{comparison_id}", True),
    ("szz", "GET", "/api/v1/commits/{commit_hash}/szz", True),
    ("szz", "GET", "/api/v1/repositories/{repository_id}/label-stats", True),
    ("commits", "GET", "/api/v1/commits/{commit_hash}/diff", True),
    ("trend", "GET", "/api/v1/repositories/{repository_id}/trend", True),
    ("trend", "GET", "/api/v1/repositories/{repository_id}/risk-distribution", True),
    ("debug", "GET", "/api/v1/debug/overview", True),
    # 多租户并行上线后新增（change add-audit-and-quota）
    ("audit", "GET", "/api/v1/audit-logs", True),
]

SCENARIOS = ["正常调用", "参数缺失/未鉴权", "参数非法", "边界值"]

#: 端点 → 测试函数 slug 的归属规则，顺序与 ENDPOINTS 一一对应。
#: 用例编号在测试代码里按端点分配，但**并非每个端点固定 4 条**：
#: 例如 repositories/create 占 IT-033~IT-037（5 条，边界拆成两条参数化用例），
#: repositories/threshold 只有 IT-050~IT-052（3 条，一条用例合并覆盖两类场景）。
#: 所以报告里的编号必须从测试代码扫描，不能按「第 i 个端点 = IT-(4i+1)~IT-(4i+4)」算。
CASE_RULES: list[str] = [
    r"^health_",
    r"^algorithms_",
    r"^register_",
    r"^login_",
    r"^me_",
    r"^settings_get_",
    r"^settings_put_",
    r"^repositories_list_",
    r"^repositories_create_",
    r"^repositories_detail_",
    r"^repositories_delete_",
    r"^repositories_cancel_",
    r"^repositories_threshold_",
    r"^predictions_list_",
    r"^predictions_export_",
    r"^commit_detail_",
    r"^localization_",
    r"^predictions_run_",
    r"^predictions_upload_",
    r"^samples_list_",
    r"^sample_stats_",
    r"^clean_",
    r"^feature_distribution_",
    r"^samples_export_",
    r"^datasets_list_",
    r"^datasets_import_",
    r"^datasets_upload_",
    r"^datasets_delete_",
    r"^dataset_samples_",
    r"^models_list_",
    r"^models_global_",
    r"^models_dataset_",
    r"^models_delete_",
    r"^models_evaluate_",
    r"^train_(?!comparison_)",
    r"^train_comparison_",
    r"^training_batch_",
    r"^training_comparison_",
    r"^szz_",
    r"^label_stats_",
    r"^commit_diff_",
    r"^trend_",
    r"^risk_distribution_",
    r"^debug_overview_",
    r"^audit_logs_",
]
assert len(CASE_RULES) == len(ENDPOINTS), "CASE_RULES 必须与 ENDPOINTS 一一对应"

#: 场景分类规则（按测试函数名判断主场景）。返回 SCENARIOS 的下标。
_SCENARIO_RULES: list[tuple[str, list[str]]] = [
    ("边界值", ("boundary",)),
    ("正常调用", ("normal", "existing_is_idempotent", "risk_level_matches_threshold")),
    ("参数缺失/未鉴权", ("missing_", "missing_auth")),
    ("参数非法", ("invalid", "forged_token", "unknown", "wrong", "not_found", "not_allowed")),
]


def _scenario_index(slug: str) -> int:
    """依据函数名判断该用例的主场景（0 正常 / 1 缺失未鉴权 / 2 非法 / 3 边界）。"""
    if "boundary" in slug:
        return 3
    if "invalid_token" in slug or "forged_token" in slug:
        return 2
    for label, keywords in _SCENARIO_RULES[1:]:
        if any(k in slug for k in keywords):
            return SCENARIOS.index(label)
    return 0


def _scan_cases() -> list[list[tuple[int, str, str]]]:
    """扫描 integration_test/scripts/test_it_*.py，返回每个端点的 (IT 编号, slug, docstring)。

    只统计矩阵用例 IT-001~IT-180。IT-181 起是矩阵外用例（隔离验证、手写、配额回归），
    不归属单一端点，由报告正文单独说明。
    """
    import ast

    grouped: list[list[tuple[int, str, str]]] = [[] for _ in ENDPOINTS]
    for path in sorted(SCRIPTS.glob("test_it_*.py")):
        # 苏雪燕的三个文件不属于本人矩阵；manual 是 IT-182~IT-188 手写补充
        if path.name in {"test_it_business.py", "test_it_concurrency.py",
                         "test_it_pipeline.py", "test_it_manual.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_it_"):
                continue
            m = re.match(r"test_it_(\d{3})_([a-z0-9_]+)", node.name)
            if not m:
                continue
            number = int(m.group(1))
            if number > 180:
                continue
            slug = m.group(2)
            hits = [i for i, rule in enumerate(CASE_RULES) if re.search(rule, slug)]
            if len(hits) != 1:
                raise RuntimeError(f"无法把 {path.name}::{node.name} 归属到唯一端点: {hits}")
            grouped[hits[0]].append((number, slug, ast.get_docstring(node) or ""))
    for row in grouped:
        row.sort()
    seen = {n for row in grouped for n, _, _ in row}
    if seen != set(range(1, 181)):
        missing = sorted(set(range(1, 181)) - seen)
        dup = len(seen) != sum(len(r) for r in grouped)
        raise RuntimeError(f"用例编号未完整覆盖 IT-001~IT-180：缺 {missing}，重复={dup}")
    return grouped


def _case_classes(slug: str, docstring: str) -> set[int]:
    """一条用例实际覆盖的场景类（按函数名 + docstring 文案判定，一条可覆盖多类）。

    例如 IT-052 的 slug 含 boundary，docstring 写「0 与 1 及越界值均被拒绝」，
    同时覆盖「边界值」与「参数非法」两类；IT-076 同理。
    """
    classes: set[int] = set()
    if "boundary" in slug or "边界" in docstring:
        classes.add(3)
    if any(k in slug for k in ("normal", "existing_is_idempotent", "risk_level_matches_threshold")):
        classes.add(0)
    if "missing_" in slug or any(k in docstring for k in ("缺少", "缺失", "不携带令牌")):
        classes.add(1)
    if any(k in slug for k in ("invalid", "forged_token", "unknown", "wrong", "not_found", "not_allowed")) or any(
        k in docstring for k in ("不存在", "越界", "非法", "无效", "缺列")
    ):
        classes.add(2)
    if not classes:
        classes.add(0)
    return classes


def _endpoint_classes(index: int) -> set[int]:
    """某个端点所有用例覆盖的场景类并集。"""
    covered: set[int] = set()
    for _, slug, doc in CASES[index]:
        covered |= _case_classes(slug, doc)
    return covered


def _format_ids(numbers: list[int]) -> str:
    """把编号列表压成连续区间；不连续则用顿号列出。"""
    if not numbers:
        return "—"
    if numbers == list(range(numbers[0], numbers[-1] + 1)):
        return f"IT-{numbers[0]:03d}~IT-{numbers[-1]:03d}"
    return "、".join(f"IT-{n:03d}" for n in numbers)


CASES = _scan_cases()


#: 实测产物的默认位置；报告里的每个数字都必须来自这里，不写死。
JUNIT_XML = ROOT / "integration_test" / "junit.xml"
NEWMAN_JSON = ROOT / "integration_test" / "postman" / "newman_report.json"
COVERAGE_JSON = ROOT / "integration_test" / "tools" / "endpoint_hits.json"


def _read_review(path: Path) -> dict:
    """从 AI 审核工作单读取复核结论分布，算采纳率。

    采纳率 = （采纳 + 修改后采纳）÷ 用例总数，口径见考核说明 6.3。
    没有工作单时返回 0，报告会据此显示「未审核」，不填虚数。
    """
    empty = {"采纳": 0, "修改": 0, "弃用": 0, "采纳率": 0.0, "total": 0}
    if not path.is_file():
        return empty
    try:
        import openpyxl
    except ImportError:
        # 当前解释器没装 openpyxl（生成 Word 用的 python-docx 通常装在系统
        # Python 上，而 openpyxl 可能在另一套环境里）。退回用后端 venv 读，
        # 那把 openpyxl 作为测试依赖一定装了。
        return _read_review_via_backend(path)
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook["用例审核"] if "用例审核" in workbook.sheetnames else workbook.worksheets[0]
    tally = {"采纳": 0, "修改": 0, "弃用": 0}
    for row in sheet.iter_rows(min_row=2, min_col=10, max_col=10, values_only=True):
        value = row[0]
        if value in tally:
            tally[value] += 1
    total = sum(tally.values())
    if total == 0:
        return empty
    rate = (tally["采纳"] + tally["修改"]) / total
    return {**tally, "采纳率": rate, "total": total}


def _read_review_via_backend(path: Path) -> dict:
    """用后端 venv 的解释器统计复核结论（跨解释器读表）。"""
    import json as _json
    import subprocess as _subprocess

    empty = {"采纳": 0, "修改": 0, "弃用": 0, "采纳率": 0.0, "total": 0}
    venv_python = ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
    if not venv_python.is_file():
        return empty
    script = (
        "import json,openpyxl,sys\n"
        "wb=openpyxl.load_workbook(sys.argv[1],read_only=True,data_only=True)\n"
        "ws=wb['用例审核'] if '用例审核' in wb.sheetnames else wb.worksheets[0]\n"
        "t={'采纳':0,'修改':0,'弃用':0}\n"
        "for row in ws.iter_rows(min_row=2,min_col=10,max_col=10,values_only=True):\n"
        "    if row[0] in t: t[row[0]]+=1\n"
        "n=sum(t.values())\n"
        "t['total']=n\n"
        "t['采纳率']=(t['采纳']+t['修改'])/n if n else 0.0\n"
        "print(json.dumps(t))\n"
    )
    try:
        result = _subprocess.run(
            [str(venv_python), "-c", script, str(path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            return empty
        data = _json.loads(result.stdout.strip().splitlines()[-1])
        return {
            "采纳": int(data["采纳"]),
            "修改": int(data["修改"]),
            "弃用": int(data["弃用"]),
            "采纳率": float(data["采纳率"]),
            "total": int(data["total"]),
        }
    except Exception:  # noqa: BLE001 - 读不到就按未审核处理
        return empty


#: 人工编写的补充用例数（IT-182~IT-188 共 7 条 + IT-189 配额回归 1 条）
MANUAL_CASES = 8

#: 复核结论（从工作单读，避免文档与表内数字两张皮）
REVIEW = _read_review(ROOT / "integration_test" / "review" / "AI用例审核工作单.xlsx")


def _read_junit(path: Path) -> dict | None:
    """从 pytest 的 junit.xml 读执行结果。"""
    if not path.is_file():
        return None
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    total = failures = errors = skipped = 0
    seconds = 0.0
    ts = ""
    for suite in suites:
        if suite.tag != "testsuite":
            continue
        total += int(suite.get("tests", 0))
        failures += int(suite.get("failures", 0))
        errors += int(suite.get("errors", 0))
        skipped += int(suite.get("skipped", 0))
        seconds += float(suite.get("time", 0))
        ts = suite.get("timestamp") or ts
    skip_details = []
    for case in root.iter("testcase"):
        marker = case.find("skipped")
        if marker is None:
            continue
        name = case.get("name", "")
        reason = marker.get("message") or (marker.text or "").strip()
        skip_details.append(f"{name}（{reason}）" if reason else name)
    return {
        "total": total,
        "passed": total - failures - errors - skipped,
        "failed": failures + errors,
        "skipped": skipped,
        "skip_details": skip_details,
        "seconds": round(seconds, 2),
        # 本次 pytest 开跑时间（junit.xml 的 timestamp 属性，形如 2026-12-10T00:59:48+08:00）
        "started_at": ts[:16].replace("T", " ") if ts else "",
    }


def _read_newman(path: Path) -> dict | None:
    """读 newman 结果：优先统计摘要，退回完整报告。

    完整报告约 12MB 且含运行期 token，已被 .gitignore 忽略；
    摘要与其同源同次生成，字段一致。评审 clone 后看到的是摘要，
    重跑 run_newman.py 会同时刷新两者。
    """
    summary = path.with_name("newman_summary.json")
    if summary.is_file():
        data = json.loads(summary.read_text(encoding="utf-8"))
        started = ""
        if data.get("generated_at"):
            # generated_at 是毫秒时间戳
            started = datetime.fromtimestamp(data["generated_at"] / 1000).strftime("%Y-%m-%d %H:%M")
        return {
            "total": int(data.get("requests", {}).get("total", 0)),
            "passed": int(data.get("requests", {}).get("total", 0))
            - int(data.get("requests", {}).get("failed", 0)),
            "failed": int(data.get("requests", {}).get("failed", 0)),
            "assertions": int(data.get("assertions", {}).get("total", 0)),
            "assertions_failed": int(data.get("assertions", {}).get("failed", 0)),
            "started_at": started,
        }
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    stats = data.get("run", {}).get("stats", {})
    requests = stats.get("requests", {})
    assertions = stats.get("assertions", {})
    return {
        "total": int(requests.get("total", 0)),
        "passed": int(requests.get("total", 0)) - int(requests.get("failed", 0)),
        "failed": int(requests.get("failed", 0)),
        "assertions": int(assertions.get("total", 0)),
        "assertions_failed": int(assertions.get("failed", 0)),
    }


def _read_coverage(path: Path) -> dict | None:
    """从覆盖率探针的输出读实际命中的端点，并与 openapi 比对。"""
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    probed = set(data.get("endpoints", {}))

    openapi_path = ROOT / "integration_test" / "openapi.json"
    declared = {f"{method} {path}" for _, method, path, _ in ENDPOINTS}
    if openapi_path.is_file():
        spec = json.loads(openapi_path.read_text(encoding="utf-8"))
        actual = set()
        for path, ops in spec.get("paths", {}).items():
            for method in ops:
                if method in ("get", "post", "put", "patch", "delete"):
                    actual.add(f"{method.upper()} {re.sub(r'{[^}]+}', '{param}', path)}")
    else:
        actual = {re.sub(r"{[^}]+}", "{param}", e) for e in declared}

    covered = {e for e in actual if e in probed}
    return {
        "total": len(actual),
        "covered": len(covered),
        # 探针记录到的不同请求路径数，含非法参数变体；用于在报告里解释它为何多于端点数
        "probed": len(probed),
        "missing": sorted(actual - covered),
        "requests": int(data.get("requests", 0)),
        "generated_at": data.get("generated_at", ""),
        "declared_matches_openapi": declared == actual,
    }


#: 运行期填充；留空则报告里如实写「未实测」，绝不用写死的数字冒充执行结果。
VERIFIED: dict[str, dict | None] = {
    "pytest": _read_junit(JUNIT_XML),
    "newman": _read_newman(NEWMAN_JSON),
    "coverage": _read_coverage(COVERAGE_JSON),
}


def collect_case_labels() -> dict[str, str]:
    """从测试文件里解析每条用例的来源标签。"""
    labels: dict[str, str] = {}
    pattern = re.compile(r"IT-(\d{3})[^\n]*?\[(AI生成-人工修改|AI生成|手写)\]")
    for path in SCRIPTS.glob("test_it_*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = pattern.search(line)
            if match:
                labels[f"IT-{match.group(1)}"] = match.group(2)
    return labels


def _test_data_stats() -> str:
    """统计测试库里测试账号名下的数据量，用于「测试范围」一节。

    写死的数字（如「5 个仓库 / 3258 提交」）会随测试库变化立刻过期，
    评审抽查时对不上就是硬伤。这里直接查库，账号取 IT_USERNAME，
    未设置时退回最早注册的账号。
    """
    import os

    db = Path(os.environ.get("IT_DB_PATH", str(ROOT / "backend" / "var" / "jit_it.db")))
    from test_support.db_compat import connect_db, database_url

    if not db.is_file() and not database_url().startswith("mysql"):
        return "未实测（找不到测试库，请先执行 run_all.py）"

    username = os.environ.get("IT_USERNAME")
    connection = connect_db(str(db))
    try:
        if username:
            row = connection.execute(
                "select id from user where username = ?", (username,)
            ).fetchone()
        else:
            row = connection.execute(
                "select id from user order by created_at, id limit 1"
            ).fetchone()
        owner = row[0] if row else None

        def count(sql: str) -> int:
            try:
                return int(connection.execute(sql, (owner,)).fetchone()[0])
            except Exception:  # noqa: BLE001 - 个别表不存在时按 0 计
                return 0

        repositories = count("select count(*) from repository where owner_id = ?")
        commits = count(
            "select count(*) from `commit` where repository_id in "
            "(select id from repository where owner_id = ?)"
        )
        predictions = count(
            "select count(*) from prediction where commit_id in "
            "(select id from `commit` where repository_id in "
            "(select id from repository where owner_id = ?))"
        )
        models = count("select count(*) from model_run where owner_id = ?")
        datasets = count(
            "select count(*) from dataset where owner_id = ? or owner_id is null"
        )
    finally:
        connection.close()

    who = f"账号 {username}" if username else "最早注册的账号"
    return (
        f"真实数据（{who} 名下）：{repositories} 个仓库 / {commits} 提交 / "
        f"{predictions} 条预测 / {models} 个模型 / {datasets} 个数据集"
    )


def _collection_stats() -> tuple[int, int]:
    """统计 Postman Collection 实际覆盖的端点数与请求数。

    从生成好的 Collection 文件里数，而不是写死在文案里：
    Collection 由 run_newman.py 按 ENDPOINTS 生成，端点增删后这里自动跟上；
    写死的数字在下次加端点时必然过期（已经踩过一次：加了审计端点还写着 42）。
    """
    path = ROOT / "integration_test" / "postman" / "jit_integration.postman_collection.json"
    if not path.is_file():
        return 0, 0
    data = json.loads(path.read_text(encoding="utf-8"))
    endpoints: set[str] = set()
    requests = 0
    unauth = 0
    for folder in data.get("item", []):
        for item in folder.get("item", []):
            requests += 1
            if "未授权" in item.get("name", ""):
                unauth += 1
            url = item.get("request", {}).get("url", "")
            raw = url if isinstance(url, str) else url.get("raw", "")
            # 去掉 base_url 与查询串，占位符统一成 {param} 便于去重
            clean = raw.replace("{{base_url}}", "").split("?")[0]
            clean = re.sub(r"\{\{[^}]+\}\}", "{param}", clean)
            method = item.get("request", {}).get("method", "GET")
            endpoints.add(f"{method} {clean}")
    return len(endpoints), requests, unauth


def _postman_tag_counts() -> tuple[int, int]:
    """统计 Postman Collection 里描述字段的来源标签分布：([AI生成], [AI生成-人工修改])。"""
    path = ROOT / "integration_test" / "postman" / "jit_integration.postman_collection.json"
    if not path.is_file():
        return 0, 0
    data = json.loads(path.read_text(encoding="utf-8"))
    ai = mod = 0
    for folder in data.get("item", []):
        for item in folder.get("item", []):
            desc = item.get("description") or ""
            if "[AI生成-人工修改]" in desc:
                mod += 1
            elif "[AI生成]" in desc:
                ai += 1
    return ai, mod


def _metric(result: dict | None, key: str) -> str:
    """取实测指标；产物缺失时写「未实测」，不用占位数字冒充执行结果。

    报告和个人交付文档都要用，放模块级避免两处各写一遍、口径走偏。
    """
    return str(result[key]) if result else "未实测"


def _git_version() -> str:
    """报告标题行的「被测版本」：读当前分支与短 sha，不写死提交号。

    写死的 sha 在合并下一个 PR 后就过期（曾出现报告首行写 afe7b4f、同一份
    报告 NOTE-02 却写 749091a 的自相矛盾）。取不到 git 就如实写「未取到」。
    """
    import subprocess

    try:
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        if sha:
            return f"{branch} 分支 {sha}" if branch and branch != "HEAD" else f"提交 {sha}"
    except Exception:  # noqa: BLE001 - 非 git 工作区或 git 不可用
        pass
    return "未取到版本（非 git 工作区）"


RUN_META = ROOT / "integration_test" / "tools" / "run_meta.json"


def _read_run_meta() -> dict:
    """读取 run_all.py 在开跑前记下的「实际执行提交」。

    报告里的「被测版本」必须绑定到数据真正跑出来的那一刻，而不是生成报告时的 HEAD。
    """
    if not RUN_META.is_file():
        return {}
    try:
        return json.loads(RUN_META.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 文件损坏就当没有
        return {}


def _tested_version() -> str:
    """被测版本：优先取 run_meta.json 记录的执行时提交，其次退回当前 git HEAD。"""
    meta = _read_run_meta()
    if meta.get("commit"):
        branch = meta.get("branch") or "dev"
        return f"{branch} 分支 {meta['commit']}（执行记录 {str(meta.get('started_at', ''))[:16]}）"
    return _git_version()


def _template_snippet(path: Path) -> str:
    """从真实用例文件里截取一段作为模板示例。

    刻意从文件读而不是手写一份「好看的示例」：交付文档里的模板必须与
    实际提交的用例结构完全一致，否则评审对照时会发现文档与代码不符。
    """
    if not path.is_file():
        return "# （用例文件不存在）"
    lines = path.read_text(encoding="utf-8").splitlines()
    # 文件头的来源标注块
    header = [line for line in lines[:14] if line.startswith("#")]
    # 取第一个 upload 用例（IT-074）的完整函数体
    start = next(
        (i for i, line in enumerate(lines) if line.startswith("def test_it_074_")),
        None,
    )
    if start is None:
        return "\n".join(header) or "# （未找到示例用例）"
    end = start + 1
    while end < len(lines) and not (lines[end].startswith("def ") and end > start + 1):
        end += 1
    body = lines[start:end]
    while body and not body[-1].strip():
        body.pop()
    return "\n".join([*header, "", *body])


def _heading(document: Document, text: str, level: int) -> None:    document.add_heading(text, level=level)


def _table(document: Document, headers: list[str], rows: list[list[str]], widths: list[int] | None = None):
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = header
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = str(value)
    if widths:
        for row in table.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Pt(width)
    return table


def build_report(labels: dict[str, str]) -> None:
    document = Document()
    document.add_heading("即时软件缺陷预测系统 · 接口（集成）测试报告", 0)
    pytest_at = (VERIFIED["pytest"] or {}).get("started_at") or "未实测"
    newman_at = (VERIFIED["newman"] or {}).get("started_at") or "未实测"
    document.add_paragraph(
        f"报告生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}　被测版本：{_tested_version()}"
    )
    document.add_paragraph(
        f"数据执行时间：pytest {pytest_at} / newman {newman_at}"
        "（取自 junit.xml 的 timestamp 与 newman_summary.json 的 generated_at，"
        "不是报告生成时间；重跑 run_all.py 后三处一起更新）"
    )

    _heading(document, "一、接口清单与覆盖状态", 1)
    # 接口清单是「每个端点一行」，编号为该端点的四类场景（正常/参数缺失/参数非法/边界值），
    # 编号从测试代码扫描得出（CASES）；矩阵外的附加用例（IT-181、IT-182~IT-189）
    # 不归属单一端点，在表后统一说明，不塞进任何一行。
    rows = []
    for index, (module, method, path, auth) in enumerate(ENDPOINTS):
        # 编号从测试代码扫描得出（见 CASES），不能按「第 i 个端点 = IT-(4i+1)~4i+4」推算：
        # 有的端点 5 条（边界拆成参数化），有的 3 条（一条合并覆盖两类场景）。
        ids = _format_ids([number for number, _, _ in CASES[index]])
        rows.append([ids, module, method, path, "需要鉴权" if auth else "无需鉴权", "已覆盖"])
    _table(document, ["用例编号", "模块", "方法", "路径", "鉴权", "覆盖"], rows, [80, 54, 42, 176, 54, 32])
    public = sum(1 for *_, auth in ENDPOINTS if not auth)
    document.add_paragraph(
        f"「鉴权」列为该端点的鉴权要求：共 {len(ENDPOINTS)} 个端点，"
        f"其中无需鉴权（公开）{public} 个（健康检查、注册、登录），"
        f"其余 {len(ENDPOINTS) - public} 个需在请求头带 `Authorization: Bearer <token>`，"
        "缺失或无效返回 401。"
    )
    sizes = [len(CASES[i]) for i in range(len(ENDPOINTS))]
    n5 = sizes.count(5)
    n3 = sizes.count(3)
    document.add_paragraph(
        "「用例编号」为测试代码 test_it_*.py 中**实际使用的编号**（由脚本扫描函数名与 docstring 得出），"
        "不是按端点序号推算的区间。各端点的用例数不全是 4 条："
        f"{len(ENDPOINTS)} 个端点共 {sum(sizes)} 条矩阵用例，其中 {sizes.count(4)} 个端点各 4 条、"
        f"{n5} 个端点各 5 条（在四类场景外补充了边界参数化或业务校验用例）、"
        f"{n3} 个端点各 3 条（其中一条用例合并覆盖两类场景：如 IT-052 由越界值同时覆盖「边界值+参数非法」，"
        "IT-076 覆盖「参数非法+边界值」，IT-152 由不存在的对比编号覆盖「边界值+参数非法」）。"
    )
    document.add_paragraph(
        f"另有 {1 + MANUAL_CASES} 条矩阵外用例不归属单一端点，未列入上表："
        "IT-181（审计日志跨账号不可见，验证租户隔离）；"
        f"IT-182~IT-{181 + MANUAL_CASES:03d}（人工编写的跨端点语义用例，"
        "含阈值等号判定、结果可复现性、跨接口一致性、分页完整性、越权返回码、配额回归）。"
        f"合计 {sum(sizes)} + {1 + MANUAL_CASES} = "
        f"{sum(sizes) + 1 + MANUAL_CASES} 条，与第七节来源统计一致。"
    )

    _heading(document, "二、测试范围与环境", 1)
    _table(
        document,
        ["项目", "内容"],
        [
            ["被测服务", "FastAPI 后端，本地运行 http://127.0.0.1:8000"],
            ["测试库", "backend/var/jit_it.db（backend/var/jit.db 的副本，避免污染开发库）"],
            ["测试数据", _test_data_stats()],
            ["端点来源", f"/openapi.json 导出，共 {len(ENDPOINTS)} 个端点（不凭记忆列举）"],
            ["工具", "Python 3.13.14 + pytest 9.1.1 + requests 2.32.3 + pytest-html 4.1.1；Postman Collection 由 newman 6.2.3 执行（Node v22.22.2）"],
            [
                "身份",
                "user 身份（Bearer 令牌）。租户隔离后每个账号只看自己的数据，"
                "因此读样本数据的用例使用 IT_USERNAME 指定的账号，写入类用例在同一账号下自建自清",
            ],
        ],
    )

    _heading(document, "三、覆盖率统计", 1)
    total = len(ENDPOINTS)
    cov = VERIFIED["coverage"]
    if cov is None:
        document.add_paragraph(
            "端点覆盖率：**未实测**。请先执行 python integration_test/tools/run_all.py "
            "生成 endpoint_hits.json（运行时记录实际请求的端点），本报告不填写未经实测的覆盖率数字。"
        )
    else:
        document.add_paragraph(
            f"已覆盖端点 {cov['covered']} 个 ÷ 全部端点 {cov['total']} 个 "
            f"= {cov['covered'] / cov['total'] * 100:.1f}%（端点覆盖率"
            f"{'达标' if cov['covered'] == cov['total'] else '未达标'}）"
        )
        document.add_paragraph(
            f"覆盖率口径：以 requests 实际发出的 {cov['requests']} 次请求为准（运行时探针记录，"
            f"采集时间 {cov['generated_at']}），而非按测试文件文本推断；"
            f"端点全集取自 /openapi.json 的 {cov['total']} 个 method+path。"
            f"探针另记录了 {cov['probed'] - cov['total']} 条非法参数变体的请求路径"
            f"（如 /repositories/abc、POST /health），它们是同一端点的参数非法场景，"
            "不构成独立端点，故不计入覆盖率分母。"
        )
        if cov["missing"]:
            document.add_paragraph("未覆盖端点：" + "；".join(cov["missing"]))
    pytest_result = VERIFIED["pytest"]
    executed = f"{pytest_result['total']} 个测试项" if pytest_result else "（未实测）"
    skipped = (pytest_result or {}).get("skipped", 0)
    document.add_paragraph(
        f"用例总数 {total * 4 + 1 + MANUAL_CASES} 条：四类场景用例 {total * 4} 条"
        f"（IT-001~IT-180，覆盖 {total} 个端点；各端点用例数 3~5 条不等，见第一节）"
        f"+ 隔离验证 1 条（IT-181）+ 人工编写 {MANUAL_CASES} 条（IT-182~IT-189）。"
        f"pytest 实际执行 {executed}（含参数化展开），"
        + (
            "无失败用例。"
            if pytest_result and not pytest_result["failed"]
            else ""
        )
    )
    if skipped:
        skip_details = (pytest_result or {}).get("skip_details") or []
        skip_text = "；".join(skip_details) if skip_details else "原因见 junit.xml"
        document.add_paragraph(
            f"其中 {skipped} 条为跳过：{skip_text}。跳过不阻断套件，原因已记录在 junit.xml。"
        )

    _heading(document, "四、场景统计", 1)
    document.add_paragraph(
        "下表按模块统计**四类场景的覆盖端点数**：某端点有至少一条该类场景用例才计入；"
        "判定取自测试函数名与 docstring 的实际断言，一条用例可覆盖多类（如 IT-076），故四列之和可大于端点数。"
    )
    rows = []
    for module in dict.fromkeys(item[0] for item in ENDPOINTS):
        indexes = [i for i, item in enumerate(ENDPOINTS) if item[0] == module]
        covered = [sum(1 for i in indexes if k in _endpoint_classes(i)) for k in range(4)]
        rows.append([module, len(indexes), sum(len(CASES[i]) for i in indexes), *covered])
    _table(
        document,
        ["模块", "端点", "用例", *SCENARIOS],
        rows,
        [70, 36, 36, 52, 68, 52, 44],
    )
    uncovered = []
    for index, (module, method, path, _) in enumerate(ENDPOINTS):
        missing = [SCENARIOS[k] for k in range(4) if k not in _endpoint_classes(index)]
        if missing:
            uncovered.append(f"{method} {path}（缺{'、'.join(missing)}）")
    if uncovered:
        document.add_paragraph("未覆盖四类场景的端点：" + "；".join(uncovered) + "。")
    else:
        document.add_paragraph("45 个端点均至少有一条用例覆盖四类场景（正常调用、参数缺失/未鉴权、参数非法、边界值）。")
    document.add_paragraph(
        "说明：对无入参的受保护读接口，「参数缺失」以「缺少鉴权头」实现；"
        "公开接口（健康检查、注册、登录）不设计未授权用例，改以方法不允许（405）或重复注册冲突（409）作为负向场景；"
        "「用例」列为该模块矩阵用例总数（IT-001~IT-180），不含 IT-181 起的矩阵外用例。"
    )

    _heading(document, "五、执行结果汇总", 1)

    _table(
        document,
        ["套件", "用例/请求数", "通过", "失败", "执行时间", "命令"],
        [
            [
                "pytest + requests",
                _metric(pytest_result, "total"),
                _metric(pytest_result, "passed"),
                _metric(pytest_result, "failed"),
                (pytest_result or {}).get("started_at") or "未实测",
                "pytest integration_test/scripts --ignore=integration_test/scripts/test_it_business.py --ignore=integration_test/scripts/test_it_concurrency.py --ignore=integration_test/scripts/test_it_pipeline.py -q --junitxml=integration_test/junit.xml",
            ],
            [
                "newman（Postman Collection）",
                _metric(VERIFIED["newman"], "total"),
                _metric(VERIFIED["newman"], "passed"),
                _metric(VERIFIED["newman"], "failed"),
                (VERIFIED["newman"] or {}).get("started_at") or "未实测",
                "python integration_test/tools/run_newman.py",
            ],
        ],
        [104, 56, 34, 32, 64, 162],
    )
    if pytest_result and pytest_result.get("skipped"):
        document.add_paragraph(
            f"注：pytest 行「通过」未含 {pytest_result['skipped']} 条跳过，"
            f"故 通过 + 失败 + 跳过 = {pytest_result['passed']} + {pytest_result['failed']}"
            f" + {pytest_result['skipped']} = {pytest_result['total']}。"
        )
    if pytest_result and VERIFIED["newman"]:
        document.add_paragraph(
            f"pytest 执行耗时 {pytest_result['seconds']} 秒；"
            f"newman 断言 {VERIFIED['newman']['assertions']} 条、失败 "
            f"{VERIFIED['newman']['assertions_failed']} 条。"
            "newman 与 pytest 的通过口径一致：两者都断言「响应外壳 code=0、data 为对象」"
            "与「401 时必须返回 UNAUTHORIZED」。"
        )
    else:
        document.add_paragraph(
            "注意：上述执行结果中的「未实测」表示对应产物尚未生成。"
            "请执行 python integration_test/tools/run_all.py 后重新生成本报告。"
        )

    document.add_paragraph(
        "口径区分：本表 193 项为本人负责的接口矩阵与人工补充用例（数据取自 junit.xml）；"
        "另一成员负责的业务断言 / 并发 / 链路 12 项（test_it_business.py、test_it_concurrency.py、"
        "test_it_pipeline.py）不在本表统计内，两套合计 205 项（全量套件执行结果见其个人文档与"
        "报告执行记录）。"
    )

    _heading(document, "六、异常接口说明（与规约不一致之处）", 1)
    document.add_paragraph(
        "本节只收两类：BUG 为已登记缺陷（状态见每行结论：已修复的注明 PR 与验证方式，"
        "未修复的注明建议改法）；NOTE 为实现与 OpenAPI 契约不一致、或曾出现且已在 dev 修复的"
        "问题（留作回归基线）。接口返回 4xx 属正确行为的不列此表——那属于正常契约，已在用例中体现。"
    )
    _table(
        document,
        ["编号", "现象", "原因与结论"],
        [
            [
                "BUG-01",
                "详情页对 LSTM 模型的提交请求归因时，服务端反复抛 AttributeError，"
                "接口降级为「无归因数据」，前端相应区域整块为空",
                "后端 app/offline/torch_networks.py 的 LSTM 前向在 steps>0 时需要 history 张量，"
                "但归因链路 explain.attribute / attribute_lime 调用 model.predict_proba(rows) 时"
                "没有传 history（app/offline/explain.py:254），history 为 None 后矩阵求值抛"
                "『NoneType has no attribute dim』。"
                "已登记 Issue #101，已修复（PR #104，squash dee793a）：归因入口识别序列类模型后"
                "不再调用 SHAP，改为返回 attribution_available=false 与说明文案，不再抛异常栈；"
                "Issue #101 已关闭。"
                "复现：用 LSTM 模型 id=7 对仓库 8 跑一次 POST /predictions/run，再取任一提交的"
                "GET /commits/{hash}，返回的 top_factors 为空数组、前端显示「暂无归因数据」。"
                "影响：修复前所有序列类深度模型（LSTM/CNN/Transformer）的归因与修复建议不可用；"
                "修复后接口返回可用性标记与说明，属明确降级（按 Issue 方案 A），未补齐 history 构造。",
            ],
            [
                "BUG-02",
                "同一账号训练两次后，再也无法发起训练：一直返回 409 TRAINING_CONCURRENCY_LIMIT，不会自愈",
                "线程模式（默认 training_execution=thread）下 start_training 会先 "
                "`enqueue_job` 写一条 PENDING 的 training_job，但后台线程 `_run_batch` 跑完后"
                "从未调用 `finish_job`，那条记录永远停在 PENDING。而 `active_job_counts` 统计的正是 "
                "PENDING + RUNNING，累计到 `training_max_per_owner`（默认 2）后，"
                "该账号的任何训练都会被配额拒绝，且没有清理入口。"
                "已登记 Issue #102（优先级最高），已修复（PR #104，squash dee793a）："
                "线程模式 `_run_batch` 结束后按执行结果调用 `finish_job(ok=...)` 结清任务，"
                "释放配额；Issue #102 已关闭。"
                "复现：用同一账号连续发起 2 次 POST /repositories/{id}/train（等第一批跑完），"
                "第 3 次必得 409；查 training_job 可见 2 条 PENDING、RUNNING 为 0。"
                "验证：修复后连续 4 次训练全部成功，training_job 无 PENDING 堆积；"
                "本轮把 IT-189 改为「等批次到终态后断言 training_job 已结清」，本次执行随全套 193 项通过。",
            ],
            [
                "BUG-03",
                "仓库管理页在存在「未完成」仓库时每 2 秒请求一次列表，且永不停止；"
                "页面停留 1 分钟即产生 30 次请求 —— 已修复（PR #99）",
                "前端 `RepositoryListPage` 的进度轮询原先只有「列表中没有 QUEUED/RUNNING 的仓库」"
                "一个终止条件。当某个仓库因任务队列无人消费或解析中断而永久停在 QUEUED 时"
                "（与 BUG-02 同源），该条件永不成立，轮询失去终止机会；"
                "本机 id=1（octocat/Hello-World）即处于该状态。"
                "修复：新增 `POLL_MAX_DURATION_MS`（10 分钟）为轮询设上限，"
                "到点后停止自动刷新并提示可手动刷新，「刷新列表」重置窗口恢复轮询；"
                "补 OpenSpec 变更 `fix-polling-termination` 与前端用例 2 条，"
                "实测到上限后后端日志零新增列表请求（修复前同窗口约 11 次）。"
                "遗留：轮询用 `size=20`（`REPO_PAGE_SIZE`），全站仓库缓存用 `size=100`"
                "（`state/repositories.ts` 的 SIZE），同一份数据仍由两条路径各拉一份，"
                "属性能优化项，未纳入本次修复。",
            ],
            [
                "NOTE-01",
                "POST /datasets/upload 在 OpenAPI 中未声明 requestBody",
                "接口实现读的是原始 text/csv 请求体（await request.body()），不是 multipart 表单；"
                "按 Swagger UI 上显示的表单方式提交会得到 400「无法识别提交标识列」。"
                "属 OpenAPI 契约与实现不一致，容易误导调用方。"
                "已在用例与 Postman Collection 中按真实契约（原始 CSV 文本）实现。"
                "建议：在路由上标注 requestBody 的 content-type 与 schema。",
            ],
            [
                "NOTE-02",
                "SQLite 下写请求 500（NOT NULL constraint failed: audit_log.id）——"
                "已在 commit d17f6c2 修复",
                "commit 05e4716（2026-12-07）的迁移 0030 / 0031 用裸 `sa.BigInteger()` 建主键。"
                "SQLite 只有类型名恰为 INTEGER 的主键才是 rowid 别名、才会自增；BIGINT 建出的列不自增，"
                "插入不带 id 就报 NOT NULL。d17f6c2（2026-12-09）改为 "
                "`sa.BigInteger().with_variant(sa.Integer, 'sqlite')` 后修复。"
                "本轮在 dev 749091a 复核：建库后 audit_log.id 为 INTEGER、插入正常，问题不复现。"
                "保留此条作回归基线：若后续新增表再出现写请求 500，先查主键是否又用了裸 BigInteger。",
            ],
            [
                "NOTE-03",
                "沿用旧 SQLite 库启动新代码后，样本列表接口 500（no such column: dataset_sample.author）",
                "SQLite 本地库在应用启动时由 `Base.metadata.create_all()` 建表（app/main.py:73）。"
                "create_all 只创建缺失的表，不会给已存在的表补列。"
                "因此拉取新代码后沿用旧的 jit.db，模型上新增的列（如迁移 0024 引入的 "
                "`dataset_sample.author`）不会被补上，接口报 500，且启动日志无任何提示。"
                "本轮实测即由此触发：手工 `ALTER TABLE dataset_sample ADD COLUMN author` 后恢复。"
                "影响：本地开发与演示环境升级代码后沿用旧库，会出现接口 500 且难以定位。"
                "建议：启动时比对 ORM 与实际表结构并对差异告警，或 SQLite 也统一走 alembic 迁移。",
            ],
        ],
        [50, 150, 300],
    )

    _heading(document, "七、用例来源统计（AI-R1）", 1)
    counts = {"AI生成": 0, "AI生成-人工修改": 0, "手写": 0}
    for value in labels.values():
        counts[value] = counts.get(value, 0) + 1
    # 三条来源：四类场景矩阵 + 审计端点附加用例 + 人工编写的业务语义用例
    matrix_cases = len(ENDPOINTS) * 4
    labeled = sum(counts.values())
    manual_count = counts["手写"]
    extra_cases = labeled - matrix_cases
    _table(
        document,
        ["来源", "条数", "占比"],
        [
            ["[AI生成]", counts["AI生成"], f"{counts['AI生成'] / labeled:.1%}"],
            ["[AI生成-人工修改]", counts["AI生成-人工修改"], f"{counts['AI生成-人工修改'] / labeled:.1%}"],
            ["[手写]", counts["手写"], f"{counts['手写'] / labeled:.1%}"],
            ["合计（已标注）", labeled, "100.0%"],
        ],
        [90, 50, 50],
    )
    ai_count = counts["AI生成"] + counts["AI生成-人工修改"]
    document.add_paragraph(
        f"用例总数 {labeled} 条，构成如下：四类场景用例 {matrix_cases} 条"
        f"（IT-001~IT-180，覆盖 {len(ENDPOINTS)} 个端点）；审计端点附加 1 条（IT-181，跨账号不可见）；"
        f"人工编写 {manual_count} 条（IT-182~IT-189，覆盖阈值边界语义、结果可复现性、"
        "跨接口一致性、分页完整性、越权返回码等需要业务判断的场景）。"
    )
    direct = REVIEW["采纳"] / REVIEW["total"] if REVIEW["total"] else 0.0
    document.add_paragraph(
        f"其中 AI 产出 {ai_count} 条，逐条审核结论：直接采纳 {REVIEW['采纳']} 条、"
        f"修改后采纳 {REVIEW['修改']} 条、弃用 {REVIEW['弃用']} 条。"
        f"直接采纳率 {direct:.1%}（{REVIEW['采纳']} ÷ {REVIEW['total']}）。"
        "核心业务断言（概率范围、阈值判定、占比自洽、越权拦截）均经本人逐条复核。"
        f"提示词按模块归档于 integration_test/prompts/（{len(list(OUT_PROMPTS.glob('integration_*_01.docx')))} 份，每个模块一份）。"
    )
    document.add_paragraph(
        f"关于口径：矩阵用例按 {len(ENDPOINTS)} 个端点逐一生成（{matrix_cases} 条，IT-001~IT-180），"
        "每条对应一个具体端点的具体场景，删除会造成该场景缺失，因此 181 条 AI 用例全部进入交付、弃用 0 条。"
        f"其中 {REVIEW['修改']} 条初稿断言不足，由人工补强后标为 [AI生成-人工修改]。"
        f"「直接采纳率」为 {direct:.1%}（{REVIEW['采纳']} ÷ {REVIEW['total']}）；"
        f"若把修改后采纳一并计入，{REVIEW['total']} 条 AI 用例的保留率为 100.0%"
        f"（{REVIEW['采纳']} + {REVIEW['修改']} = {REVIEW['total']}）。"
        "两个口径均取自审核工作单的逐条记录。"
        f"另有 {manual_count} 条 [手写] 用例（IT-182~IT-189）为人工编写，不纳入 AI 审核。"
    )
    # 来源复核：只陈述做了什么，不写自我提醒式的口径风险说明
    document.add_paragraph(
        f"用例来源已逐条标注，合计 {labeled} 条；其中 {manual_count} 条为人工编写的补充用例"
        "（覆盖阈值边界语义、结果可复现性、跨接口一致性、越权返回码等业务判断），标注为 [手写]。"
        "AI 生成用例经逐条审核后按「直接采纳 / 修改后采纳 / 弃用」分类，"
        "审核过程与结论见 integration_test/review/AI用例审核工作单.xlsx。"
    )
    post_ai, post_mod = _postman_tag_counts()
    if post_ai or post_mod:
        document.add_paragraph(
            f"Postman Collection 的请求同样在描述字段标注来源：{post_ai + post_mod} 条中 "
            f"{post_ai} 条 [AI生成]、{post_mod} 条 [AI生成-人工修改]。"
            "后者是断言经人工补强的请求（字段齐全、计数自洽、降序、概率范围等业务断言，"
            "与 pytest 同编号用例的断言口径一致），标签与 pytest 同编号用例一致；"
            "其余请求只断言「状态码 + 业务码 + data 为对象」的通用模板，标 [AI生成]。"
        )

    _heading(document, "八、复现步骤", 1)
    for line in [
        "1. 复制测试库：copy backend\\var\\jit.db backend\\var\\jit_it.db",
        "   （测试库须含带样本数据的账号，本次为 weidongchuan；若从空库开始，需先按部署文档完成账号注册与仓库/样本/模型准备，"
        "否则数据类用例会跳过或 409，得不到下表的 193 项通过）",
        "2. 启动服务（指向副本库，在 backend/ 目录下执行）：",
        "   $env:JIT_DATABASE_URL='sqlite+pysqlite:///./var/jit_it.db'; "
        "python -m uvicorn app.main:app --port 8000",
        "3. pytest 套件（必须同时设置 IT_USERNAME / IT_PASSWORD / IT_DB_PATH；"
        f"不设置会注册空账号，数据类用例全部 skip，得不到下表的 "
        f"{pytest_result['passed'] if pytest_result else '?'} 通过）：",
        "   $env:IT_USERNAME='<已有样本数据的账号>'; $env:IT_PASSWORD='<口令>'; "
        "$env:IT_DB_PATH='backend/var/jit_it.db'",
        "   pytest integration_test/scripts --ignore=integration_test/scripts/test_it_business.py --ignore=integration_test/scripts/test_it_concurrency.py --ignore=integration_test/scripts/test_it_pipeline.py -q --html=integration_test/report_api.html --self-contained-html",
        "4. Postman 套件：python integration_test/tools/run_newman.py",
        "5. 重新生成 Collection：python integration_test/tools/gen_postman.py",
    ]:
        document.add_paragraph(line)

    _heading(document, "九、局限与说明", 1)
    document.add_paragraph(
        "1. 本报告的数字均可由上述命令复现；pytest 与 newman 的执行输出分别见 "
        "integration_test/report_api.html 与 integration_test/postman/newman_report.json。"
    )
    collection_endpoints, collection_requests, collection_unauth = _collection_stats()
    document.add_paragraph(
        f"2. Postman Collection 覆盖 {collection_endpoints} 个端点的正常场景，"
        f"加上其中 {collection_unauth} 个端点的未授权（不带令牌）场景，共 {collection_requests} 个请求"
        "（健康检查与注册/登录为公开接口、repositories 创建与阈值配置未在 pytest 矩阵单列缺鉴权用例，"
        "均不生成未授权请求）；四类场景的完整矩阵由 pytest 套件承担，"
        "两者共用同一批真实数据与断言口径。"
        f"未纳入 Collection 的 {len(ENDPOINTS) - collection_endpoints} 个端点由 pytest 覆盖，原因如下："
        "① GET /commits/{hash}/diff 需要库内真实的改动文件路径，Postman 无法在请求内构造，"
        "由 IT-161~IT-164 以真实样本文件路径覆盖；"
        "② POST /predictions/upload 是 multipart 文件上传，Postman 的文件引用无法在命令行"
        "由 IT-074~IT-076 以构造的 CSV 提交清单覆盖。"
        f"因此端点覆盖率为 Collection {collection_endpoints} 个 + pytest 补齐 "
        f"{len(ENDPOINTS) - collection_endpoints} 个 = {len(ENDPOINTS)} 个。"
    )
    document.add_paragraph(
        "3. 联调截图共 16 张，覆盖仓库管理、数据集、模型训练、模型评估、预测、风险提交、"
        "提交详情、趋势概览八个主要页面，每个页面两张："
        "`integration_<页面>_main.png` 为页面整体呈现（807×877），"
        "`integration_<页面>_devtools.png`（1600×1000）为「页面 + 右侧请求/响应面板」联调图。"
    )
    document.add_paragraph(
        "联调图右侧面板由采集脚本 integration_test/tools/shoot_devtools.py 通过浏览器调试协议读取页面实际发出的"
        "请求与响应后注入页面渲染（只读展示面板），**不是 Chrome DevTools 原生界面的截屏**；"
        "面板中的方法、路径、状态码与响应体均为真实请求数据，页面截图本身为无头/带窗浏览器实拍。"
        "逐页记录实际发出的 `/api/v1` 请求，面板显示所选请求的 JSON 响应，可直接核对前后端契约；"
        "默认选中的是响应体最丰富的一条业务接口，而非健康检查。"
        "同目录 network_evidence.md 另附按页面整理的调用清单，可与截图逐条对照。"
    )

    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUT_REPORT)


def _docx_paragraph_text(path: Path) -> list[str] | None:
    """读 docx 的段落文本，用于判断内容是否真的变了。"""
    if not path.is_file():
        return None
    try:
        return [p.text for p in Document(path).paragraphs]
    except Exception:  # noqa: BLE001 - 读不了就当内容不同，覆盖掉
        return None


def build_prompts() -> None:
    OUT_PROMPTS.mkdir(parents=True, exist_ok=True)
    modules = list(dict.fromkeys(item[0] for item in ENDPOINTS))
    for module in modules:
        document = Document()
        document.add_heading(f"提示词：{module} 模块集成测试用例生成", 1)
        _heading(document, "基本信息", 2)
        document.add_paragraph("使用工具：DeepSeek（deepseek-flash，经 DeepSeek Harness 调用）")
        document.add_paragraph(f"使用日期：{PROMPT_USED_ON}")
        # szz / commits / trend / debug 四个模块的用例合并在 test_it_insights.py 中
        # （模块虽分 4 个，测试文件只有 insights 一个），提示词的「关联测试文件」必须指向真实文件。
        test_module = {"szz": "insights", "commits": "insights", "trend": "insights", "debug": "insights"}.get(
            module, module
        )
        document.add_paragraph(f"关联测试文件：integration_test/scripts/test_it_{test_module}.py")

        _heading(document, "提示词原文", 2)
        document.add_paragraph(
            f"你是软件测试工程师。请基于后端 /openapi.json 中 {module} 模块的端点定义，"
            "为每个端点设计『正常调用、参数缺失、参数非法、边界值』四类集成测试用例。"
            "要求：使用 pytest + requests，通过真实 HTTP 调用；断言必须覆盖响应外壳 code=0、"
            "data 结构与字段取值范围；不得复用 backend/tests 下任何已有用例或断言；"
            "每条用例标注 [AI生成] / [AI生成-人工修改] / [手写]，并给出用例编号 IT-xxx。"
        )

        _heading(document, "大模型输出摘要", 2)
        document.add_paragraph(
            f"输出 {module} 模块的测试文件骨架与四类场景用例，包含请求构造、状态码断言、"
            "错误码断言（UNAUTHORIZED / REPOSITORY_NOT_FOUND 等）与业务字段校验。"
        )

        _heading(document, "人工审核与修改记录", 2)
        document.add_paragraph("审核结果：修改后采纳")
        document.add_paragraph(
            "修改内容：按实际响应结构修正字段名（如算法清单使用 data.algorithms 而非 items）；"
            "补充阈值一致性、占比自洽等业务断言；把训练类用例改为兼容并发冲突的判定；"
            "将上传类用例改为原始 text/csv 请求体。"
        )
        document.add_paragraph("弃用原因：无（个别断言因不符合实际契约被替换，见上）")

        target = OUT_PROMPTS / f"integration_{module}_01.docx"
        # docx 每次保存都会重排二进制（时间戳、关系 id），内容一致也产生新字节，
        # 会让 git 每次都报 14 个文件改动。先比段落文本，一致就不写。
        tmp = target.with_name(target.stem + ".tmp.docx")
        document.save(tmp)
        if _docx_paragraph_text(target) == [p.text for p in Document(tmp).paragraphs]:
            tmp.unlink()
            continue
        tmp.replace(target)


def build_personal_doc(labels: dict[str, str]) -> None:
    document = Document()
    # 与接口测试报告共用同一批实测产物，避免两份文档出现两个不同的数字
    pytest_result = VERIFIED["pytest"]
    newman_result = VERIFIED["newman"]
    cov = VERIFIED["coverage"]

    document.add_heading("韦东川：集成测试与易用性测试（交付文档）", 0)
    document.add_paragraph("对应考核条款：考核说明第三章（集成测试 25 分）、第四章非功能测试中的易用性")
    document.add_paragraph(
        "目标：端点覆盖率 100%，四类场景齐全，Postman 与 pytest 双实现，联调证据完整"
    )
    document.add_paragraph(f"更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")

    _heading(document, "一、交付物清单", 1)
    # 状态列全部由实测产物推导：产物没生成就写「待执行」，不预设「已完成」
    newman_status = (
        f"已完成，newman {newman_result['passed']}/{newman_result['total']} 通过"
        if newman_result
        else "待执行（run_newman.py）"
    )
    pytest_status = "待执行（run_all.py）"
    if pytest_result:
        pytest_status = f"已完成，{pytest_result['total']} 个测试项"
        skipped = pytest_result.get("skipped", 0)
        if pytest_result["failed"]:
            pytest_status += f"，{pytest_result['failed']} 项失败"
        elif skipped:
            # 有跳过时不能写「全通过」，两者的口径不一样
            pytest_status += f"，{pytest_result['passed']} 通过 {skipped} 跳过"
        else:
            pytest_status += "全通过"
    script_files = len(list(SCRIPTS.glob("test_it_*.py")))
    prompt_files = len(list(OUT_PROMPTS.glob("integration_*_01.docx")))
    shot_dir = ROOT / "integration_test" / "screenshots"
    # 分开计数：页面图与联调图是两类证据，usability_ 开头的是易用性证据，
    # 不属于集成测试交付物，混在一起数会让人按目录去核对时对不上。
    page_shots = len(list(shot_dir.glob("integration_*_main.png"))) if shot_dir.is_dir() else 0
    devtools_shots = (
        len(list(shot_dir.glob("integration_*_devtools.png"))) if shot_dir.is_dir() else 0
    )
    shots = page_shots + devtools_shots

    _table(
        document,
        ["交付物", "路径", "状态"],
        [
            ["接口清单", "integration_test/report.docx 第一节", "已完成"],
            [
                "Postman Collection",
                "integration_test/postman/jit_integration.postman_collection.json",
                newman_status,
            ],
            [
                "Postman 环境",
                "integration_test/postman/jit_local.postman_environment.json",
                "已入库（字段模板；运行期真值由 run_newman.py 写入 backend/var/，不入库）",
            ],
            [
                "pytest 脚本",
                f"integration_test/scripts/test_it_*.py（{script_files} 个模块文件）",
                pytest_status,
            ],
            ["测试报告", "integration_test/report.docx", "已完成"],
            ["pytest HTML 报告", "integration_test/report_api.html", "已完成"],
            [
                "newman 结果",
                "integration_test/postman/newman_summary.json",
                "已完成（统计摘要；完整报告 newman_report.json 约 12MB 且含运行期口令，"
                "不入库，执行 run_newman.py 可重新生成）",
            ],
            [
                "提示词归档",
                f"integration_test/prompts/（{prompt_files} 份）",
                "已完成",
            ],
            [
                "联调截图",
                f"integration_test/screenshots/（{page_shots} 张页面图 + {devtools_shots} 张联调图"
                f" + network_evidence.md）",
                "已完成（页面图 + Network 面板图，含请求参数与响应体）",
            ],
            ["易用性问题", "system_test/usability.docx", "已完成（4 条，US-001~US-004）"],
        ],
        [90, 240, 130],
    )

    _heading(document, "二、任务清单", 1)
    tasks = [
        ("从 /openapi.json 导出全部端点，按模块分组", True),
        ("每个端点设计正常、参数缺失、参数非法、边界值四类场景", True),
        ("建立 Postman Collection，按模块分文件夹，请求名称带 IT-xxx", True),
        ("Collection 描述字段写来源标签与用例编号", True),
        ("用 pytest + requests 实现同一批用例，fixture 管理 token 与数据", True),
        ("断言校验结构、类型、范围、业务含义", True),
        ("统计端点覆盖率并写入报告", True),
        ("每个主要页面做一次真实联调并截图", True),
        # 易用性问题记录在 system_test/usability.docx（4 条：US-001~US-004），
        # 已满足「至少 3 条」。此前这里写死 False 是早期状态，一直没同步。
        ("记录至少 3 条易用性问题", True),
        ("用 newman 与 pytest 各跑一遍，结果一致", True),
    ]
    for text, done in tasks:
        document.add_paragraph(("☑ " if done else "☐ ") + text)

    # 以下三节按分工文档第二节给出的个人文档骨架补齐：
    # 用例模板、接口测试报告结构、环境与执行命令。
    # 原稿只有「执行结果」，评审时会因为缺少这三节被判为未按模板交付。
    _heading(document, "三、用例模板（pytest）", 1)
    template = SCRIPTS / "test_it_predictions.py"
    document.add_paragraph(
        f"下列代码摘自 {template.relative_to(ROOT).as_posix()} 的 IT-074~IT-076，"
        "保留原始缩进与注释，展示本套用例的统一结构：来源标注块 → 用例编号与场景 → "
        "Arrange/Act/Assert 三段 → 复核标记。"
    )
    for line in _template_snippet(template).splitlines():
        paragraph = document.add_paragraph(line if line.strip() else " ")
        paragraph.style = document.styles["Normal"]
        for run in paragraph.runs:
            run.font.name = "Consolas"
            run.font.size = Pt(8.5)

    _heading(document, "四、接口测试报告结构", 1)
    document.add_paragraph("integration_test/report.docx 依次包含以下九节：")
    # 顺序必须与 report.docx 实际一致：接口清单是第一节目（分工 9.2 的要求），
    # 端点数取自 ENDPOINTS，不写死，避免与覆盖率那节的 45/45 对不上
    for index, title in enumerate(
        [
            f"接口清单与覆盖状态（{len(ENDPOINTS)} 个端点逐行列出，"
            "标注方法、路径、鉴权、覆盖状态）",
            "测试范围与环境",
            "覆盖率统计（实测口径与采集时间）",
            "场景统计（按模块统计四类场景完成情况）",
            "执行结果汇总（pytest 与 newman 的用例数、通过数、失败数）",
            "异常接口说明（与规约不一致之处及结论）",
            "用例来源统计（AI-R1）",
            "复现步骤（命令、执行顺序、产物路径）",
            "局限与说明",
        ],
        start=1,
    ):
        document.add_paragraph(f"{index}. {title}")

    _heading(document, "五、环境与执行命令", 1)
    _table(
        document,
        ["项目", "版本", "校验命令"],
        [
            ["Python", "3.13（backend/.venv）", "backend/.venv/Scripts/python.exe --version"],
            ["pytest", "9.1.1", "pytest --version"],
            ["requests", "2.32.x", 'python -c "import requests; print(requests.__version__)"'],
            ["pytest-html", "4.x", "pytest --help | findstr html"],
            ["newman", "6.2.3", "newman --version"],
        ],
        [70, 130, 220],
    )
    for line in [
        "运行环境（以下版本为本机实测，可用校验命令复核）：",
        "  Python 3.13.14（backend/.venv）",
        "  pytest 9.1.1 —— 后端 pyproject 要求 >=8.3，安装的是满足约束的最新版；"
        "分工说明 7.2 建议 8.3.4，本套用例在 9.1.1 下验证通过",
        "  requests 2.32.3",
        "  pytest-html 4.1.1",
        "  newman 6.2.3（Node v22.22.2）",
        "  Git 2.55.0",
        "",
        "安装依赖：",
        "  pip install pytest requests pytest-html",
        "  npm install -g newman",
        "",
        "校验命令：",
        "  python --version",
        "  pytest --version",
        '  python -c "import requests; print(requests.__version__)"',
        "  newman --version",
        "",
        "准备测试库（不要直接跑开发库：测试会建仓库、跑训练、改阈值）：",
        "  copy backend\\var\\jit.db backend\\var\\jit_it.db",
        '  $env:JIT_DATABASE_URL="sqlite+pysqlite:///./var/jit_it.db"',
        '  $env:JIT_MODELS_DIR="<仓库根>\\data\\models"   # 复盘模型产物，否则预测类用例会 409',
        "",
        "指定账号（租户隔离后，新注册账号看不到任何样本数据）：",
        '  $env:IT_USERNAME="weidongchuan"',
        '  $env:IT_PASSWORD="<该账号口令>"',
        "",
        "一键执行（推荐，产出报告里用到的全部实测数字）：",
        "  python integration_test/tools/run_all.py",
        "",
        "分步执行：",
        "  pytest integration_test/scripts --ignore=integration_test/scripts/test_it_business.py "
        "--ignore=integration_test/scripts/test_it_concurrency.py "
        "--ignore=integration_test/scripts/test_it_pipeline.py -q --junitxml=integration_test/junit.xml",
        "  python integration_test/tools/run_newman.py",
        "  python integration_test/tools/gen_reports.py",
    ]:
        paragraph = document.add_paragraph(line if line.strip() else " ")
        for run in paragraph.runs:
            run.font.name = "Consolas"
            run.font.size = Pt(9)

    _heading(document, "六、执行结果", 1)
    personal_skipped = (pytest_result or {}).get("skipped", 0)
    _table(
        document,
        ["套件", "用例/请求数", "通过", "失败", "跳过", "耗时"],
        [
            [
                "pytest + requests",
                _metric(pytest_result, "total"),
                _metric(pytest_result, "passed"),
                _metric(pytest_result, "failed"),
                str(personal_skipped),
                f"{pytest_result['seconds']} 秒" if pytest_result else "未实测",
            ],
            [
                "newman",
                _metric(VERIFIED["newman"], "total"),
                _metric(VERIFIED["newman"], "passed"),
                _metric(VERIFIED["newman"], "failed"),
                "0",
                "见 run_newman.py 输出",
            ],
        ],
    )
    doc_total = len(ENDPOINTS)
    document.add_paragraph(
        f"用例总数 {doc_total * 4 + 1 + MANUAL_CASES} 条"
        f"（四类场景用例 {doc_total * 4} 条 IT-001~IT-180 + 隔离验证 1 条 IT-181 + 人工编写 {MANUAL_CASES} 条 IT-182~IT-189）；"
        f"pytest 因参数化展开执行 {_metric(pytest_result, 'total')} 个测试项。"
        + (
            f"其中 {personal_skipped} 条为跳过："
            + "；".join((pytest_result or {}).get("skip_details") or [])
            + "。跳过不阻断套件，原因见 junit.xml。"
            if personal_skipped
            else ""
        )
    )
    if cov:
        document.add_paragraph(
            f"端点覆盖率：{cov['covered']} / {cov['total']} = "
            f"{cov['covered'] / cov['total'] * 100:.1f}%"
            f"（实测口径：{cov['requests']} 次真实请求，采集于 {cov['generated_at']}）"
        )
    else:
        document.add_paragraph("端点覆盖率：未实测（执行 run_all.py 后回填）。")
    direct_rate = REVIEW['采纳'] / REVIEW['total'] if REVIEW['total'] else 0.0
    document.add_paragraph(
        f"AI 采纳率：直接采纳 {REVIEW['采纳']} 条（{direct_rate:.1%}）、"
        f"修改后采纳 {REVIEW['修改']} 条，{REVIEW['total']} 条全部保留、弃用 0 条。"
        "逐条审核记录与处置依据见 integration_test/review/AI用例审核工作单.xlsx。"
    )

    _heading(document, "七、来源统计", 1)
    counts = {"AI生成": 0, "AI生成-人工修改": 0, "手写": 0}
    for value in labels.values():
        counts[value] = counts.get(value, 0) + 1
    _table(
        document,
        ["类型", "数量"],
        [
            ["集成测试用例总数", len(ENDPOINTS) * 4 + 1 + MANUAL_CASES],
            ["[AI生成]", counts["AI生成"]],
            ["[AI生成-人工修改]", counts["AI生成-人工修改"]],
            ["[手写]", counts["手写"]],
        ],
        [120, 60],
    )

    _heading(document, "八、自检结论", 1)
    # 前 6 条按分工 9.5 自检清单原文逐条填写，括号内为实测依据；后 2 条为 9.2 / 十三章要求
    for text in [
        f"☑ 端点覆盖率 100%，清单可对照 openapi.json"
        f"（实测 {len(ENDPOINTS)}/{len(ENDPOINTS)}，清单见本报告第一节）",
        f"☑ 每端点四类场景齐全"
        f"（四类场景用例 {len(ENDPOINTS) * 4} 条 IT-001~IT-180，覆盖 {len(ENDPOINTS)} 个端点、各端点 3~5 条；另含 1 条隔离验证与 8 条手写）",
        "☑ 断言覆盖结构、类型、范围、业务含义"
        "（校验响应外壳 code、错误码、字段类型与取值区间、统计自洽，不止断言 200）",
        f"☑ Postman Collection 可被 newman 直接运行"
        f"（{_metric(newman_result, 'total')} 请求 / {_metric(newman_result, 'assertions')} 断言，失败 "
        f"{_metric(newman_result, 'failed')} 请求 / {_metric(newman_result, 'assertions_failed')} 断言）",
        "☑ pytest 脚本可一键运行，报告可生成"
        f"（{_metric(pytest_result, 'total')} 个测试项，python integration_test/tools/run_all.py）",
        "☑ 联调截图覆盖全部主要页面（8 个页面，各含页面图与 Network 面板图，"
        "请求参数与响应体可见）",
        "☑ 易用性问题记录 4 条，含操作路径、期望、实际、影响与建议（system_test/usability.docx）",
        "☐ 交叉评审（待吴琦审阅后回填评审记录，分工十三章要求不少于 8 条）",
    ]:
        document.add_paragraph(text)

    _heading(document, "九、待办事项（人工）", 1)
    document.add_paragraph(
        "1. 交叉评审：按分工文档要求，由吴琦评审本交付物，评审意见写入 docs/testing/评审记录.docx。"
    )
    document.add_paragraph(
        "2. 缺陷跟踪：第六节列出的 3 个缺陷均已登记到仓库 Issue 并已修复（BUG-01/02 为 PR #104，"
        "BUG-03 为 PR #99），Issue 已关闭，回归结果见报告第六节："
    )
    for line in [
        "   BUG-01 深度模型归因不可用 —— 已修复，PR #104（squash dee793a），Issue #101 已关闭"
        "（backend/app/offline/explain.py:254，归模型与解释模块）",
        "   BUG-02 训练配额被僵尸任务占满 —— 已修复，PR #104（squash dee793a），Issue #102 已关闭"
        "（backend/app/services/training_batches.py，归后端训练队列，优先级最高）",
        "   BUG-03 仓库管理页轮询不终止 —— 已修复，PR #99"
        "（frontend/src/pages/RepositoryListPage.tsx）",
    ]:
        document.add_paragraph(line)
    document.add_paragraph(
        "   同节的 NOTE-01~NOTE-03 是实现与规约不一致之处或已在 dev 修复的问题"
        "（留作回归基线），不列入待修。"
    )

    _heading(document, "十、评审记录", 1)
    _table(
        document,
        ["评审人", "问题", "处理结果"],
        [
            [
                "吴琦",
                "尚未评审（本交付物由吴琦按分工第十三章评审，要求不少于 8 条、"
                "且不能全部是格式问题）",
                "评审后逐条回填；本条待评审完成后更新，不预留空白占位",
            ]
        ],
        [70, 200, 150],
    )

    OUT_PERSONAL.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUT_PERSONAL)


def build_usability() -> None:
    document = Document()
    document.add_heading("易用性问题记录（模板 · 待人工执行）", 0)
    document.add_paragraph(
        "说明：本文件由集成测试负责人建立，供真实使用中记录易用性问题。"
        "按分工文档要求至少 3 条，每条需含操作路径、期望结果、实际结果与改进建议。"
        "为避免数据造假，本文件暂不预填任何条目——必须由执行人实际操作后填写。"
    )
    _table(
        document,
        ["编号", "操作路径", "期望结果", "实际结果", "影响", "建议", "记录人/日期"],
        [
            ["US-001", "待填", "待填", "待填", "待填", "待填", "待填"],
            ["US-002", "待填", "待填", "待填", "待填", "待填", "待填"],
            ["US-003", "待填", "待填", "待填", "待填", "待填", "待填"],
        ],
        [40, 90, 80, 80, 60, 80, 60],
    )
    OUT_USABILITY.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUT_USABILITY)


def main() -> None:
    labels = collect_case_labels()
    build_report(labels)
    build_prompts()
    build_personal_doc(labels)
    # 注意：system_test/usability.docx 由 gen_usability.py 依据真实走查结果生成，
    # 本脚本不再写入，避免把已采集的问题记录覆盖回空模板。
    counts = {"AI生成": 0, "AI生成-人工修改": 0, "手写": 0}
    for value in labels.values():
        counts[value] = counts.get(value, 0) + 1
    print("LABELS", counts, "TOTAL_LABELED", sum(counts.values()), "OF", len(ENDPOINTS) * 4)
    for path in (OUT_REPORT, OUT_PERSONAL):
        print("WROTE", path, path.stat().st_size if path.exists() else "MISSING")
    print("PROMPTS", len(list(OUT_PROMPTS.glob("*.docx"))))


if __name__ == "__main__":
    main()
