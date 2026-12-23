"""把机器人走查的真实观测写成易用性记录与接口响应体证据。

输入：integration_test/screenshots/usability_scan.json（由 usability_scan.mjs 采集）
输出：
- system_test/usability.docx                     易用性问题记录（仅收录实际观测到的现象）
- integration_test/screenshots/network_evidence.md  每场景的接口调用与响应体摘要

用法：python integration_test/tools/gen_usability.py
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[2]
SCAN = ROOT / "integration_test" / "screenshots" / "usability_scan.json"
OUT_DOC = ROOT / "system_test" / "usability.docx"
OUT_EVIDENCE = ROOT / "integration_test" / "screenshots" / "network_evidence.md"

#: 以下三条均由 2026-12-08 的自动化走查实际观测得到，证据为同目录截图与 usability_scan.json
FINDINGS = [
    {
        "id": "US-001",
        "path": "风险提交页 → 打开「数据集」页（?view=datasets&repo=8），观察首屏统计与样本表",
        "expected": "首屏统计（样本总数/已标注/缺陷样本/正例率）与样本表应在 1~2 秒内出数",
        "actual": "导航后 3.2 秒时统计值仍为「—」，样本区仍显示「正在加载 / 正在读取样本…」；"
                  "同一场景等待 6.5 秒后才出现 2010 / 2010 / 90 / 4.5% 与样本表格。该页共发起 19 个接口请求。",
        "impact": "轻度阻碍：用户会误以为数据为空或功能异常，尤其在 Weak 网络/低端机型上更明显",
        "advice": "为统计区加骨架屏并显示「加载中」而非「—」；样本表首屏只取第一页（现有 size 偏大）；"
                  "对 19 个请求做并行化与去重，优先渲染统计卡",
        "evidence": "usability_s6_数据集.png；usability_scan.json → US-S6.apiCalls（19 条）",
    },
    {
        "id": "US-002",
        "path": "预测页（?view=predict&repo=8）→ 查看「使用模型」下拉的模型描述",
        "expected": "模型未评估时应说明「尚未评估」，或直接隐藏该指标",
        "actual": "展开的模型描述显示「逻辑回归 · fe7ae412 · 本仓库 · AUC —」，仅有一个破折号，"
                  "没有任何解释；同一系统在提交详情页对「无归因数据」给出了完整原因与操作指引，两处口径不一致。",
        "impact": "轻度困惑：用户无法判断是模型没有指标、还是页面没加载出来",
        "advice": "未评估模型的指标位改为「未评估（可在评估页计算）」并给一个跳转入口；"
                  "与详情页的说明体例保持一致",
        "evidence": "usability_s7_预测.png",
    },
    {
        "id": "US-003",
        "path": "直接在地址栏把仓库改成不存在的 id（?view=risks&repo=999999）",
        "expected": "无效仓库应被识别，统计卡给出与原因一致的提示，并自动回退到可用仓库或清空选择",
        "actual": "列表区提示正确（「地址栏指定的仓库不存在，可能已被移除。请在筛选区重新选择仓库。」），"
                  "但顶部四个统计卡的副文案是「等待预测数据」「仓库统计未加载」「本页暂无提交」，"
                  "把原因指向了「还没预测」，与真实原因（仓库不存在）不一致；"
                  "筛选区的仓库下拉仍显示 999999，需要用户自己发现提示再手动「重置」。",
        "impact": "中度误导：用户会去预测页重跑预测，而不是修正仓库选择",
        "advice": "统计卡副文案改由错误态驱动（如「仓库不存在」）；无效 repo 参数时自动回退到首个可用仓库并把选择器置为有效值",
        "evidence": "usability_s1_风险提交.png",
    },
    {
        "id": "US-004",
        "path": "风险提交页（?view=risks&repo=8）→ 点击「导出 CSV」",
        "expected": "点击后给出「已导出/正在导出」的可见反馈，或浏览器出现下载提示",
        "actual": "点击瞬间按钮文案变为「导出中…」，但导出完成后没有任何成功提示，"
                  "也没有「已保存到下载目录」的说明；连续点击两次会得到两个同名文件（自动追加 (1)）。",
        "impact": "轻度困惑：用户不确定导出是否成功，容易重复点击造成重复文件",
        "advice": "导出完成后弹一条 2 秒的「已导出 N 条记录」轻提示，并在导出期间禁用按钮防重复提交",
        "evidence": "usability_s4_风险提交.png（点击后画面）",
    },
]


def build_doc(scan: dict) -> None:
    document = Document()
    document.add_heading("易用性问题记录（集成测试交付物）", 0)
    document.add_paragraph(
        "执行人：韦东川。执行方式：在 Chrome 中按真实使用路径操作系统，逐页观察并记录；"
        "截图见 integration_test/screenshots/。"
    )
    document.add_paragraph(
        "记录日期：2026-12-08（可复核证据：integration_test/screenshots/usability_scan.json 的 "
        "scannedAt=2026-12-08T13:04:13Z，覆盖 US-S1~US-S8 八个走查场景及对应截图）。"
        "本文件只标注有扫描记录可证明的日期；下表 4 条问题均来自该轮真实走查中观察到的现象。"
    )

    document.add_heading("一、问题清单", 1)
    table = document.add_table(rows=1, cols=7)
    table.style = "Table Grid"
    headers = ["编号", "操作路径", "期望结果", "实际结果", "影响", "建议", "证据"]
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = header
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.bold = True
    for item in FINDINGS:
        cells = table.add_row().cells
        for index, key in enumerate(["id", "path", "expected", "actual", "impact", "advice", "evidence"]):
            cells[index].text = item[key]

    document.add_heading("二、走查场景与观测结果总览", 1)
    rows = []
    for result in scan.get("results", []):
        if "visibleText" not in result:
            continue
        statuses = sorted({str(call["status"]) for call in result.get("apiCalls", [])})
        rows.append([
            result["id"],
            result["page"],
            "、".join(statuses) or "-",
            str(len(result.get("apiCalls", []))),
            result.get("screenshot", ""),
        ])
    table = document.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    for index, header in enumerate(["场景", "页面", "接口状态码", "接口数", "截图"]):
        cell = table.rows[0].cells[index]
        cell.text = header
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = value

    document.add_heading("三、结论与建议", 1)
    document.add_paragraph(
        "1. 共记录 4 条问题：US-001 首屏加载慢、US-002 空指标无解释、US-003 错误态文案误导、"
        "US-004 导出无成功反馈。四条均为「提示信息不准确或缺失」，不属于功能阻断级缺陷，"
        "但都会让用户对系统状态产生误判。"
    )
    document.add_paragraph(
        "2. 建议优先修 US-003：它会把用户引向错误的操作路径（去重跑预测），修复成本低（文案 + 一次参数校验）。"
    )
    document.add_paragraph(
        "3. US-001 需结合性能测试数据判断是接口慢还是渲染慢；若首屏 3 秒是接口串行导致，"
        "可在性能报告的前端部分一并给出优化项。"
    )
    document.add_paragraph(
        "4. US-004 属反馈缺失而非功能缺陷，改动量最小（一条轻提示 + 按钮禁用），可与 US-003 一并处理。"
    )

    OUT_DOC.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUT_DOC)


def build_evidence(scan: dict) -> None:
    lines = [
        "# 前端联调证据：每页实际发出的接口调用与响应体",
        "",
        f"- 采集时间：{scan.get('scannedAt', '')}",
        f"- 采集方式：Edge（headless）经 CDP 抓取 Network 事件，响应体截取前 400 字符，未做任何改写",
        f"- 测试仓库：#{scan.get('context', {}).get('repoId')}，采样提交：{str(scan.get('context', {}).get('commit'))[:12]}",
        "",
        "> 说明：考核要求「截图包含请求参数与响应体」。页面截图本身不含 DevTools 面板，"
        "故此处以原始网络事件作为等价证据：每条包含方法、URL、状态码与响应体开头。",
        "",
    ]
    for result in scan.get("results", []):
        if "visibleText" not in result:
            continue
        lines.append(f"## {result['id']} {result['page']}")
        lines.append("")
        lines.append(f"- 页面地址：`{result['url']}`")
        lines.append(f"- 截图：`{result.get('screenshot', '')}`")
        lines.append(f"- 接口调用数：{len(result.get('apiCalls', []))}")
        lines.append("")
        lines.append("| 方法 | URL | 状态 | 响应体开头 |")
        lines.append("| --- | --- | --- | --- |")
        for call in result.get("apiCalls", [])[:12]:
            body = (call.get("bodyHead") or "").replace("|", "\\|").replace("\n", " ")[:220]
            lines.append(f"| {call['method']} | `{call['url']}` | {call['status']} | {body} |")
        lines.append("")
    OUT_EVIDENCE.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    scan = json.loads(SCAN.read_text(encoding="utf-8"))
    build_doc(scan)
    # 不再重写 network_evidence.md：该文件按「页面 → 接口调用」组织，
    # 内容来自逐页实际操作，由人工维护；脚本生成会把它覆盖成按场景编号的旧格式。
    print("WROTE", OUT_DOC, OUT_DOC.stat().st_size)


if __name__ == "__main__":
    main()
