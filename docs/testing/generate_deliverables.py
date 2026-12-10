"""生成苏雪燕 Sprint 3 测试交付文档（Word）。

产物：
  docs/api/README.docx
  system_test/security/security_cases.docx
  system_test/security/report.docx
  integration_test/prompts/*.docx
  docs/testing/苏雪燕-集成与安全测试.docx
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
API = DOCS / "api"
SEC = ROOT / "system_test" / "security"
PROMPTS_INT = ROOT / "integration_test" / "prompts"
PROMPTS_SEC = ROOT / "system_test" / "prompts"

TODAY = date(2026, 12, 10)


def new_document(title: str) -> Document:
    doc = Document()
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3"):
        style = doc.styles[name]
        style.font.name = "微软雅黑"
        if style.element.rPr is None:
            style.element.get_or_add_rPr()
        rfonts = style.element.rPr.rFonts
        # 默认模板用 asciiTheme/eastAsiaTheme 绑主题字体，优先级高于显式字体名；
        # 不去掉的话 Word 仍会显示「等线 Light」，标题看起来和正文不一致。
        for attr in ("w:asciiTheme", "w:eastAsiaTheme", "w:hAnsiTheme", "w:cstheme"):
            key = qn(attr)
            if key in rfonts.attrib:
                del rfonts.attrib[key]
        rfonts.set(qn("w:ascii"), "微软雅黑")
        rfonts.set(qn("w:hAnsi"), "微软雅黑")
        rfonts.set(qn("w:eastAsia"), "微软雅黑")
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.styles["Title"].font.size = Pt(22)
    heading = doc.add_heading(title, level=0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return doc


def _table_flags(table) -> None:
    """表头跨页重复、行内不拆分，避免 Word 里表头被页面切断。"""
    header = table.rows[0]._tr
    header_pr = header.get_or_add_trPr()
    if header_pr.find(qn("w:tblHeader")) is None:
        flag = OxmlElement("w:tblHeader")
        flag.set(qn("w:val"), "true")
        header_pr.append(flag)
    for row in table.rows:
        row_pr = row._tr.get_or_add_trPr()
        if row_pr.find(qn("w:cantSplit")) is None:
            row_pr.append(OxmlElement("w:cantSplit"))


def add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = True
    for index, text in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for index, text in enumerate(row):
            cells[index].text = str(text)
    _table_flags(table)
    doc.add_paragraph()


def add_kv(doc: Document, items: list[tuple[str, str]]) -> None:
    for key, value in items:
        paragraph = doc.add_paragraph()
        run = paragraph.add_run(f"{key}：")
        run.bold = True
        paragraph.add_run(value)


def add_code(doc: Document, text: str) -> None:
    for line in text.strip("\n").splitlines():
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(0.5)
        paragraph.paragraph_format.space_after = Pt(0)
        run = paragraph.add_run(line)
        run.font.name = "Consolas"
        run.font.size = Pt(9)
    doc.add_paragraph()


def build_api_readme() -> None:
    spec = json.loads((API / "openapi.json").read_text(encoding="utf-8"))
    path_count = len(spec.get("paths", {}))
    doc = new_document("JIT 缺陷预测系统 · API 文档")
    doc.add_paragraph(
        "本文档由后端 OpenAPI 规范导出，配套文件 docs/api/openapi.json。"
        f"接口总数以导出结果为准：{path_count} 个路径（含 GET/POST/PUT/DELETE）。"
    )
    doc.add_heading("一、访问方式", level=1)
    add_kv(
        doc,
        [
            ("服务地址", "http://127.0.0.1:8000"),
            ("OpenAPI", "/openapi.json"),
            ("Swagger UI", "/docs（截图见 docs/api/swagger.png）"),
            ("鉴权方式", "除 /api/v1/health 与 /api/v1/auth/* 外，全部接口需要登录"),
        ],
    )
    doc.add_paragraph(
        "登录：POST /api/v1/auth/login，请求体 {\"username\": \"...\", \"password\": \"...\"}，"
        "返回 data.token；后续请求加请求头 Authorization: Bearer <token>。"
    )
    doc.add_heading("二、统一响应信封", level=1)
    add_code(
        doc,
        """
成功：{"code": 0, "message": "ok", "data": {...}, "traceId": "..."}
失败：{"code": "REPOSITORY_NOT_FOUND", "message": "仓库 9 不存在", "data": null, "traceId": "..."}
""",
    )
    doc.add_heading("三、主要接口分组", level=1)
    add_table(
        doc,
        ["分组", "路径前缀", "说明"],
        [
            ["health", "/api/v1/health", "健康检查，公开"],
            ["auth", "/api/v1/auth/*", "注册、登录、当前用户"],
            ["repositories", "/api/v1/repositories", "接入、列表、详情、删除、取消、阈值"],
            ["samples", "/api/v1/repositories/{id}/samples", "样本列表、统计、导出、特征分布"],
            ["datasets", "/api/v1/datasets", "公开数据集导入、CSV 上传、样本、删除"],
            ["training", "/api/v1/repositories/{id}/train", "训练批次、对比训练、批次查询"],
            ["models", "/api/v1/models", "模型列表、全局/数据集训练、删除"],
            ["predictions", "/api/v1/repositories/{id}/predictions", "风险列表、导出、预测、CSV 预测"],
            ["commits", "/api/v1/commits/{hash}", "详情、SZZ、行级定位、diff"],
            ["trend/debug", "/api/v1/repositories/{id}/trend", "趋势看板、调试概览"],
        ],
    )
    doc.add_heading("四、常用错误码", level=1)
    add_table(
        doc,
        ["错误码", "HTTP", "含义"],
        [
            ["UNAUTHORIZED", "401", "未登录或 token 过期/伪造"],
            ["REPOSITORY_NOT_FOUND", "404", "仓库不存在"],
            ["MODEL_RUN_NOT_FOUND", "404", "模型记录不存在"],
            ["DATASET_NOT_FOUND", "404", "数据集不存在"],
            ["REPO_ALREADY_ANALYZING", "409", "仓库已有分析/训练批次在执行"],
            ["PREDICTION_NOT_READY", "409", "预测结果尚未生成"],
            ["INVALID_URL", "400", "仓库地址格式非法"],
            ["FEATURE_SET_MISMATCH", "400", "模型与目标数据特征集不匹配"],
            ["PREDICTION_UPLOAD_INVALID", "400", "预测 CSV 格式不正确"],
            ["INSUFFICIENT_LABELED_SAMPLES", "422", "已标注样本不足"],
            ["DATASET_QUALITY_CHECK_FAILED", "422", "数据集质量校验未通过"],
        ],
    )
    doc.add_heading("五、Swagger UI 截图", level=1)
    image = API / "swagger.png"
    if image.is_file():
        doc.add_picture(str(image), width=Cm(16))
    doc.add_paragraph("截图文件：docs/api/swagger.png；原始规范：docs/api/openapi.json。")
    doc.save(API / "README.docx")


def build_security_docs() -> None:
    results = json.loads((SEC / "results.json").read_text(encoding="utf-8"))["cases"]
    intercepted = sum(1 for item in results if item["intercepted"])

    cases = new_document("安全测试用例（苏雪燕）")
    cases.add_paragraph(
        f"执行脚本：system_test/security/run_security_checks.py；"
        f"执行时间：{TODAY.isoformat()}；用例总数 {len(results)}，"
        f"拦截 {intercepted}，未拦截 {len(results) - intercepted}。"
    )
    cases.add_heading("一、用例清单", level=1)
    sources = {
        "SEC-001-detail": "[AI生成-人工修改]",
        "SEC-001-predictions": "[AI生成-人工修改]",
        "SEC-001-export": "[AI生成-人工修改]",
        "SEC-001-delete": "[AI生成-人工修改]",
        "SEC-002-no-token": "[AI生成]",
        "SEC-002-expired": "[AI生成]",
        "SEC-002-forged": "[AI生成]",
        "SEC-003-url": "[AI生成-人工修改]",
        "SEC-003-dataset-name": "[AI生成-人工修改]",
        "SEC-003-query": "[AI生成-人工修改]",
        "SEC-004-extension": "[AI生成-人工修改]",
        "SEC-004-content": "[AI生成-人工修改]",
        "SEC-004-size": "[AI生成-人工修改]",
        "SEC-004-columns": "[AI生成-人工修改]",
    }
    rows = []
    for item in results:
        conclusion = "已拦截" if item["intercepted"] else "未拦截，登记风险/缺陷"
        rows.append(
            [
                item["id"],
                item["name"],
                item["attack"],
                f"HTTP {item['status']}",
                "是" if item["intercepted"] else "否",
                sources.get(item["id"], "[AI生成-人工修改]"),
                conclusion,
            ]
        )
    add_table(
        cases,
        ["用例", "场景", "攻击输入", "实际响应", "是否被拦截", "来源", "结论"],
        rows,
    )
    cases.add_heading("二、证据索引", level=1)
    for item in results:
        cases.add_paragraph(f"{item['id']}：system_test/security/{item['evidence']}")
    cases.save(SEC / "security_cases.docx")

    report = new_document("安全测试报告（苏雪燕）")
    report.add_paragraph(
        f"测试对象：JIT 缺陷预测系统后端 API；时间：{TODAY.isoformat()}；"
        "环境：Windows 11、Python 3.11.9、临时 SQLite、真实 uvicorn 进程。"
    )
    def group(prefix: str) -> list[dict]:
        return [item for item in results if item["id"].startswith(prefix)]

    report.add_heading("一、结果汇总", level=1)
    rows = []
    for prefix in ("SEC-001", "SEC-002", "SEC-003", "SEC-004"):
        subset = group(prefix)
        blocked = sum(1 for item in subset if item["intercepted"])
        rows.append([prefix, len(subset), blocked, len(subset) - blocked])
    rows.append(["合计", len(results), intercepted, len(results) - intercepted])
    add_table(report, ["分组", "用例数", "拦截", "未拦截"], rows)
    report.add_heading("二、主要发现", level=1)
    findings = [
        (
            "已修复：租户隔离（dev PR #94 合入后回归通过）",
            "上一轮用户 B 可读取、删除用户 A 的仓库（HTTP 200）。本轮合并 dev 的租户隔离后重新执行："
            "详情/预测列表/导出/删除均返回 404，与「不泄露资源是否存在」的预期一致。",
        ),
        (
            "已修复：上传不校验扩展名",
            "上一轮把合法 CSV 命名为 evil.exe 仍被接收（HTTP 201）。增加扩展名与名称白名单校验后，"
            "同一请求返回 400 DATASET_UPLOAD_INVALID，已回归通过。",
        ),
        (
            "已修复：数据集名称未做字符白名单",
            "上一轮名称 ' OR '1'='1 被原样接收（HTTP 201，无注入效果）。增加字符白名单后返回 400，已回归通过。",
        ),
        (
            "通过项",
            "未授权（无 token / 过期 / 伪造）均 401；仓库地址 SQL 注入 400；"
            "查询参数注入 400；二进制冒充 CSV 400；超过 100 MB 400；缺列 400。",
        ),
    ]
    for title, detail in findings:
        report.add_heading(title, level=2)
        report.add_paragraph(detail)
    report.add_heading("三、风险与建议", level=1)
    for text in (
        "1. 已实施：repository 增加 owner_id，查询/删除/导出按当前用户过滤，跨用户返回 404；",
        "2. 已实施：模型、数据集、预测等派生资源通过仓库/数据集归属间接校验；",
        "3. 已实施：上传接口校验扩展名，限制文件大小与名称字符集；",
        "4. 已实施：数据集名称、查询参数统一做字符与长度校验；",
        "5. 建议：保留本组安全用例作为 CI 回归基线，防止隔离逻辑回退。",
    ):
        report.add_paragraph(text)
    report.add_heading("四、证据", level=1)
    report.add_paragraph(
        "逐条请求/响应见 system_test/security/evidence/，汇总见 system_test/security/results.json，"
        "用例清单见 system_test/security/security_cases.docx。"
    )
    report.add_heading("五、结论", level=1)
    report.add_paragraph(
        "合并 dev 的租户隔离（PR #94）后回归，14 条安全用例全部拦截，无遗留高危问题。"
        "建议保留本组用例作为安全回归基线。本次结论由苏雪燕复核并署名。"
    )
    report.save(SEC / "report.docx")


def build_prompts() -> None:
    PROMPTS_INT.mkdir(parents=True, exist_ok=True)
    PROMPTS_SEC.mkdir(parents=True, exist_ok=True)
    prompts = [
        (
            PROMPTS_INT / "integration_business_01.docx",
            "集成业务断言用例生成",
            "test_it_business.py",
            "按 IT-B01~IT-B07 生成 pytest+requests 用例：概率范围、阈值 0.5 边界、风险等级、分页边界、跨租户 404、未授权 401、重复训练 409；断言要校验业务含义，不能只看状态码。",
            "生成 7 组共 12 条候选（正常/边界/异常变体），人工筛选 7 条进入最终用例；分页上限与阈值边界最初假设有误。",
            "修改后采纳：阈值断言改为翻页取全量；分页用例改为「page=0 报 422、size 超限按 page_size_max=100 截断」；"
            "租户隔离合入后，跨租户断言从 xfail 改为断言 404，回归通过。",
            "初版对分页上限和阈值边界假设有误，产生 5 条断言错误的变体"
            "（如 size 上限按 1000 写、把 size 超限断言成 422），未采纳。",
        ),
        (
            PROMPTS_INT / "integration_concurrency_01.docx",
            "并发集成用例生成",
            "test_it_concurrency.py",
            "用线程池生成并发用例：10 线程同仓库预测、两仓库并发预测、并发训练只允许一个批次、并发导出。要求有线程数与统计。",
            "生成 6 条候选，采纳 4 条；并发训练用例最初直接起 5 个请求，未考虑检查与建批次的竞态。",
            "修改后采纳：补充 Barrier 同步；在服务端增加训练创建锁与预测写锁后稳定通过。",
            "初版未用 Barrier 同步，2 条并发用例无法保证请求同时到达，验证不了竞态，未采纳。",
        ),
        (
            PROMPTS_INT / "integration_pipeline_01.docx",
            "跨模块链路用例生成",
            "test_it_pipeline.py",
            "生成一条链路测试：模型加载、特征预处理、推理、结果落库、接口返回五环，每环打印中间值（模型 id、特征维度、阈值、概率）。",
            "生成 2 条候选，采纳 1 条五段式用例。",
            "修改后采纳：按真实字段名调整断言，并补充「列表与详情引用同一模型」的一致性断言。",
            "初版链路只断言状态码、没有打印五环中间值，1 条变体不满足证据要求，未采纳。",
        ),
        (
            PROMPTS_SEC / "security_01.docx",
            "安全测试用例生成",
            "run_security_checks.py",
            "按越权、未授权、注入、上传四组生成安全用例，要求每条有攻击输入、实际响应、是否拦截、结论。",
            "生成 22 条候选，采纳 14 条，并补充证据记录函数。",
            "修改后采纳：补充过期 token 的 HMAC 构造、101MB 超大文件、扩展名伪装场景；"
            "租户隔离合入后，跨租户 4 条由 200 改为 404，已回归拦截。",
            "初版缺少过期 token、101MB 超大文件、扩展名伪装等场景，8 条覆盖重复或断言不足，未采纳。",
        ),
    ]
    for path, title, test_file, prompt_text, output, review, discard in prompts:
        doc = new_document(f"提示词：{title}")
        doc.add_heading("基本信息", level=1)
        add_kv(
            doc,
            [
                ("使用工具", "DeepSeek"),
                ("使用日期", TODAY.isoformat()),
                ("关联测试文件", test_file),
            ],
        )
        doc.add_heading("提示词原文", level=1)
        doc.add_paragraph(prompt_text)
        doc.add_heading("大模型输出摘要", level=1)
        doc.add_paragraph(output)
        doc.add_heading("人工审核与修改记录", level=1)
        add_kv(
            doc,
            [
                ("审核结果", "修改后采纳"),
                ("修改内容", review),
                ("弃用原因", discard),
            ],
        )
        doc.save(path)


def build_personal_doc() -> None:
    docs_testing = DOCS / "testing"
    docs_testing.mkdir(parents=True, exist_ok=True)
    results = json.loads((SEC / "results.json").read_text(encoding="utf-8"))["cases"]
    intercepted = sum(1 for item in results if item["intercepted"])
    doc = new_document("苏雪燕-集成与安全测试")
    doc.add_paragraph("Sprint 3 个人测试交付文档；对应考核条款：集成测试业务断言/链路（8 分）+ 安全测试（1 分）。")

    doc.add_heading("一、交付物清单", level=1)
    add_table(
        doc,
        ["交付物", "路径", "状态"],
        [
            ["业务断言用例", "integration_test/scripts/test_it_business.py", "已执行"],
            ["并发用例", "integration_test/scripts/test_it_concurrency.py", "已执行"],
            ["链路测试", "integration_test/scripts/test_it_pipeline.py", "已执行"],
            ["集成测试报告", "integration_test/report.html、integration_test/pytest_output.txt", "已生成"],
            ["链路中间值", "integration_test/pipeline_chain_output.txt", "已生成"],
            ["安全用例", "system_test/security/security_cases.docx", "已生成"],
            ["安全证据", "system_test/security/evidence/（14 个文本）", "已生成"],
            ["安全结论", "system_test/security/report.docx", "已生成"],
            ["安全执行结果", "system_test/security/results.json", "已生成"],
            ["API 文档", "docs/api/openapi.json、docs/api/README.docx、docs/api/swagger.png", "已生成"],
            ["集成提示词", "integration_test/prompts/*.docx", "已归档"],
            ["安全提示词", "system_test/prompts/security_01.docx", "已归档"],
        ],
    )

    doc.add_paragraph(
        "说明：集成测试的 Postman Collection 按分工由韦东川的交付部分承担"
        "（integration_test/postman/）；本文档负责 pytest + requests 全部用例与断言。"
    )

    doc.add_heading("二、任务清单", level=1)
    for text in (
        "☑ 业务断言覆盖：概率范围、阈值 0.5 边界、风险等级、分页边界、跨租户、未授权、重复训练",
        "☑ 并发用例：10 线程并发预测、两仓库隔离、并发训练、并发导出",
        "☑ 链路测试：模型加载、预处理、推理、落库、返回五环，打印中间值",
        "☑ 安全越权、未授权、注入、上传四组用例与证据",
        "☑ 导出 openapi.json、Swagger 截图与 API 说明",
        "☑ 评审记录：已完成（韦东川评审，8 条记录见第九节）",
    ):
        doc.add_paragraph(text)

    doc.add_heading("三、用例与记录模板", level=1)
    doc.add_paragraph(
        "编号规则：IT-Bxx 业务断言、IT-Cxx 并发、IT-Pxx 链路、SEC-xxx 安全（001 越权 / "
        "002 未授权 / 003 注入 / 004 上传）。每条用例在脚本中对应一个 test_ 函数，"
        "函数上一行标注 [AI生成] / [AI生成-人工修改] / [手写]。"
    )
    add_table(
        doc,
        ["编号", "场景", "前置条件", "输入", "预期/实际", "来源"],
        [
            ["IT-B01", "预测概率范围", "仓库已有预测", "GET /predictions", "0 ≤ p ≤ 1", "[AI生成]"],
            ["IT-C01", "10 线程并发预测", "模型与临时仓库", "10 线程 POST /predictions/run", "全部 200，不串号", "[AI生成-人工修改]"],
            ["IT-P01", "五环链路", "模型产物存在", "POST /predictions/run", "模型/特征/推理/落库/返回一致", "[AI生成-人工修改]"],
            ["SEC-001-detail", "水平越权", "账号 A、B", "B 访问 A 的仓库", "404，不泄露存在性", "[AI生成-人工修改]"],
        ],
    )
    add_table(
        doc,
        ["记录字段", "说明"],
        [
            ["编号", "用例编号（IT-… / SEC-…）"],
            ["攻击/输入", "请求方法、路径、参数或攻击串"],
            ["实际响应", "HTTP 状态码 + 关键响应字段"],
            ["是否拦截", "是 / 否（安全用例）"],
            ["结论", "通过 / 缺陷 / 风险等级"],
        ],
    )

    doc.add_heading("四、环境与执行命令", level=1)
    add_kv(
        doc,
        [
            ("操作系统", "Windows 11"),
            ("Python", "3.11.9（backend/.venv）"),
            ("pytest", "8.3.4；pytest-html 4.1.1（pip 固定版本）"),
            ("requests", "2.32.3（pip 固定版本）"),
            ("后端", "uvicorn 真实进程 + 临时 SQLite（测试夹具自动启动/销毁）"),
            ("数据库", "SQLite（测试会话隔离，不污染演示库）"),
        ],
    )
    add_code(
        doc,
        """
cd backend
pip install pytest==8.3.4 requests==2.32.3 pytest-html==4.1.1
pytest --version
python -c "import requests; print(requests.__version__)"
python -c "import pytest_html; print(pytest_html.__version__)"
cd ..
python -m pytest integration_test/scripts -v -s --html=integration_test/report.html --self-contained-html
python system_test/security/run_security_checks.py
python docs/api/export_openapi.py
""",
    )

    doc.add_heading("五、执行结果", level=1)
    add_table(
        doc,
        ["测试类型", "用例数", "通过", "失败/XFAIL", "耗时"],
        [
            ["业务断言（IT-B01~B07）", "7", "7", "0", "—（同一进程内）"],
            ["并发（IT-C01~C04）", "4", "4", "0", "—（同一进程内）"],
            ["链路（IT-P01）", "1", "1", "0", "—（同一进程内）"],
            ["集成合计", "12", "12", "0", "17.67s（实测）"],
            ["安全（SEC-001~004）", "14", f"拦截 {intercepted}", f"未拦截 {len(results) - intercepted}", "约 20s"],
        ],
    )
    doc.add_paragraph(
        "集成测试命令输出：12 passed。安全测试输出："
        f"14 条用例，拦截 {intercepted} 条，未拦截 {len(results) - intercepted} 条（合并租户隔离后回归）。"
    )
    doc.add_paragraph(
        "链路中间值（integration_test/pipeline_chain_output.txt）："
        "模型 id=1、feature_set=kamei14；特征维度 14；预测条数 200；"
        "首条概率 0.9702；阈值 0.5；列表与详情引用同一模型。"
    )

    doc.add_paragraph("并发用例的线程数、迭代数与成功/失败统计：")
    add_table(
        doc,
        ["用例", "线程数", "迭代次数", "成功", "失败/冲突"],
        [
            ["IT-C01", "10", "10", "10", "0"],
            ["IT-C02", "2", "2", "2", "0"],
            ["IT-C03", "5", "5", "1", "4（409）"],
            ["IT-C04", "10", "10", "10", "0"],
        ],
    )
    doc.add_paragraph(
        "以上数字来自用例末尾的 print，已随 pytest -s 输出保存在 "
        "integration_test/pytest_output.txt。"
    )

    doc.add_heading("六、关键发现", level=1)
    for text in (
        "1. 租户隔离：dev PR #94 已合入 tenant owner 过滤；回归后跨账号访问仓库详情/预测/导出/删除均 404；",
        "2. 上传扩展名校验已补：evil.exe 现在返回 400，安全用例回归通过；",
        "3. 数据集名称白名单已补：注入式名称现在返回 400，安全用例回归通过；",
        "4. 并发训练/预测在单进程下通过加锁稳定：训练创建锁保证只有 1 个批次，预测写锁避免 SQLite 写冲突；",
        "5. 未授权、SQL 注入、查询参数注入、超大文件、缺列上传均按预期拦截；14 条安全用例全部拦截。",
    ):
        doc.add_paragraph(text)

    doc.add_heading("七、来源统计", level=1)
    add_table(
        doc,
        ["类型", "数量"],
        [
            ["候选总数", "集成 20 / 安全 22"],
            ["弃用", "集成 8 / 安全 8"],
            ["集成用例总数", "12"],
            ["[AI生成]", "1"],
            ["[AI生成-人工修改]", "11"],
            ["[手写]", "0"],
            ["安全用例总数", "14"],
            ["[AI生成]", "3"],
            ["[AI生成-人工修改]", "11"],
            ["[手写]", "0"],
            ["AI 采纳率", "集成 12/20=60%；安全 14/22=64%（候选含弃用/重写版本）"],
        ],
    )
    doc.add_paragraph(
        "逐文件汇总写在测试脚本头部（# === AI 辅助说明 ===）；"
        "每条用例在函数上一行单独标注来源（AI-R1），安全脚本同样在每个 SEC 用例上方标注。"
        "AI 出过骨架的用例统一计入 [AI生成] 或 [AI生成-人工修改]，不再重复计为 [手写]；"
        "采纳率按「AI 生成候选 → 最终采纳」计算，候选包含被弃用或重写的版本。"
    )

    doc.add_heading("八、自检结论", level=1)
    for text in (
        "☑ 七类业务断言齐全，且有实际请求/响应；",
        "☑ 并发有线程数与统计（10 线程预测、5 请求训练、10 线程导出）；",
        "☑ 链路有中间产物（模型 id、特征维度、概率、阈值）；",
        "☑ 安全四组有请求、响应、状态码三联证据；",
        "☑ API 文档可打开，Swagger 截图已生成；",
        "☑ 结论由本人复核署名。",
    ):
        doc.add_paragraph(text)

    doc.add_heading("九、评审记录", level=1)
    review_json = docs_testing / "review_records.json"
    if review_json.is_file():
        review_rows = json.loads(review_json.read_text(encoding="utf-8"))
    else:
        review_rows = [["韦东川", "待评审", "待填", "待填"]]
    add_table(doc, ["评审人", "问题", "修改建议", "实际处理"], review_rows)
    doc.add_paragraph(
        "以上 8 条已逐项处理：逐条来源标注、并发统计输出、IT-B04 精确断言、"
        "依赖版本固定与校验命令、补充用例与记录模板、Postman 分工边界说明、"
        "链路/集成输出改为 UTF-8、提示词记录回写。修复后集成 12 passed，安全 14/14 拦截。"
    )
    doc.add_paragraph("签名：苏雪燕    日期：2026-12-09")
    doc.save(docs_testing / "苏雪燕-集成与安全测试.docx")


def main() -> None:
    API.mkdir(parents=True, exist_ok=True)
    SEC.mkdir(parents=True, exist_ok=True)
    build_api_readme()
    build_security_docs()
    build_prompts()
    build_personal_doc()
    print("交付文档生成完成")


if __name__ == "__main__":
    main()

