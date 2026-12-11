"""生成 AI 用例审核工作单（xlsx），供人工逐条判定处置，从而得出真实的 AI 采纳率。

判定口径（考核说明 AI-R1/R4）：
- [AI生成]：AI 产出后直接采纳，人工仅做格式调整；
- [AI生成-人工修改]：AI 产出初稿，人工改了断言逻辑/数据/场景；
- [手写]：完全由人工编写（核心业务断言必须落到这里，或由人工逐条复核）；
- 采纳率 = 采纳条数 ÷ AI 生成条数，应落在 40%~70%（<20% 或 >90% 扣 2 分）。

用法：python integration_test/tools/gen_review_sheet.py\n\n注意：本脚本产出空白模板，会清空已填结论。工作单填过后不要直接重跑，\n确需重置时加 --force。
"""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "integration_test" / "scripts"
OUT = ROOT / "integration_test" / "review" / "AI用例审核工作单.xlsx"

CORE_KEYWORDS = ("阈值", "概率", "权限", "越权", "UNAUTHORIZED", "范围", "自洽", "预算")
WEAK_HINTS = ("边界", "未授权", "非法", "缺失", "不存在")


def parse_cases() -> list[dict]:
    cases: list[dict] = []
    pattern = re.compile(
        r'^def (test_it_(\d{3})_\w+)\(([^)]*)\):\n\s+"""(IT-\d{3}[^\n]*?)"""',
        re.MULTILINE,
    )
    label_pattern = re.compile(r"\[(AI生成-人工修改|AI生成|手写)\]")
    for path in sorted(SCRIPTS.glob("test_it_*.py")):
        source = path.read_text(encoding="utf-8")
        functions = list(re.finditer(r"^def (test_it_(\d{3})_\w+)\(([^)]*)\):", source, re.MULTILINE))
        for index, match in enumerate(functions):
            name, number, params = match.group(1), match.group(2), match.group(3)
            start = match.end()
            end = functions[index + 1].start() if index + 1 < len(functions) else len(source)
            body = source[start:end]
            doc_match = re.search(r'"""(.*?)"""', body, re.S)
            doc = " ".join(doc_match.group(1).split()) if doc_match else ""
            label = label_pattern.search(doc)
            assertions = len(re.findall(r"^\s+assert ", body, re.MULTILINE))
            cases.append(
                {
                    "number": f"IT-{number}",
                    "module": path.stem.replace("test_it_", ""),
                    "file": f"integration_test/scripts/{path.name}",
                    "func": name,
                    "scenario": doc,
                    "assertions": assertions,
                    "label": label.group(1) if label else "未标注",
                }
            )
    return cases


def suggest(case: dict) -> tuple[str, str]:
    scenario = case["scenario"]
    if any(key in scenario for key in CORE_KEYWORDS):
        return "核心断言：请人工重写或逐条复核（建议记为[手写]或[AI生成-人工修改]）", "AI-R4"
    if case["assertions"] <= 2 and any(hint in scenario for hint in WEAK_HINTS):
        return "薄弱用例：可与同端点其它场景合并或弃用", "候选弃用"
    if case["assertions"] <= 2:
        return "断言偏少：建议人工补充一次业务断言", "建议修改"
    return "可直接采纳", "直接采纳"


def _already_reviewed(path: Path) -> int:
    """返回已填写的人工复核结论条数（J 列非空）。"""
    if not path.is_file():
        return 0
    try:
        from openpyxl import load_workbook
    except ImportError:
        return 0
    workbook = load_workbook(path, read_only=True, data_only=True)
    if "用例审核" not in workbook.sheetnames:
        return 0
    sheet = workbook["用例审核"]
    filled = 0
    for row in sheet.iter_rows(min_row=2, min_col=10, max_col=10, values_only=True):
        if row[0]:
            filled += 1
    return filled


def main(force: bool = False) -> None:
    # ⚠️ 本脚本生成的是空白模板，会把已填的人工复核结论清空。
    # 工作单一旦填过就不要再直接运行，否则等于丢掉审核记录。
    filled = _already_reviewed(OUT)
    if filled and not force:
        raise SystemExit(
            f"已存在 {filled} 条人工复核结论，拒绝覆盖：{OUT}\n"
            "如确实要重新生成空白模板，加 --force 参数。"
        )
    cases = parse_cases()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "用例审核"

    headers = [
        "编号", "模块", "测试文件", "测试函数", "场景说明", "断言数",
        "当前来源标注", "建议处置", "处置依据", "人工复核结论（填：采纳/修改/弃用）",
        "复核人", "复核日期", "备注",
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4C6EF5")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    counts: dict[str, int] = {}
    for case in cases:
        action, reason = suggest(case)
        counts[reason] = counts.get(reason, 0) + 1
        sheet.append([
            case["number"], case["module"], case["file"], case["func"], case["scenario"],
            case["assertions"], case["label"], action, reason, "", "", "", "",
        ])

    widths = [9, 14, 40, 46, 66, 8, 18, 46, 14, 26, 10, 12, 24]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for row in sheet.iter_rows(min_row=2, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.freeze_panes = "A2"

    # 统计页：把采纳率算法与目标写清楚，避免填错
    stats = workbook.create_sheet("统计与口径")
    lines = [
        ("用例总数", len(cases), "来自 integration_test/scripts/test_it_*.py"),
        ("[AI生成]", sum(1 for c in cases if c["label"] == "AI生成"), "AI 产出后直接采纳"),
        ("[AI生成-人工修改]", sum(1 for c in cases if c["label"] == "AI生成-人工修改"), "AI 初稿 + 人工改断言"),
        ("[手写]", sum(1 for c in cases if c["label"] == "手写"), "完全人工编写"),
        ("未标注", sum(1 for c in cases if c["label"] == "未标注"), "应为 0，否则 AI-R1 扣 5 分"),
        ("", "", ""),
        ("建议处置：核心断言", counts.get("AI-R4", 0), "必须人工重写/复核，可计入[手写]或[AI生成-人工修改]"),
        ("建议处置：候选弃用", counts.get("候选弃用", 0), "与同端点其它场景重复，可合并删除"),
        ("建议处置：建议修改", counts.get("建议修改", 0), "断言偏少，人工补一条业务断言"),
        ("建议处置：直接采纳", counts.get("直接采纳", 0), "保持[AI生成]"),
        ("", "", ""),
        ("采纳率公式", "（直接采纳 + 修改后采纳）÷ AI 生成总数", "考核说明 6.3 节"),
        ("目标区间", "40% ~ 70%", "低于 20% 或高于 90% 扣 2 分"),
        ("当前状态", "按 100% 采纳计会触发 >90% 扣分", "需按本表逐条判定后重算"),
    ]
    stats.append(["项目", "数值", "说明"])
    for cell in stats[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4C6EF5")
    for row in lines:
        stats.append(list(row))
    stats.column_dimensions["A"].width = 22
    stats.column_dimensions["B"].width = 42
    stats.column_dimensions["C"].width = 52
    for row in stats.iter_rows(min_row=2, max_row=stats.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    _harden(sheet, stats, len(cases))
    workbook.save(OUT)
    print("CASES", len(cases), "SUGGEST", counts)
    print("WROTE", OUT, OUT.stat().st_size)


def _harden(sheet, stats, total: int) -> None:
    """给工作单加「能填、填了自动算」的三件套。

    这张表是要人工逐条过 176 回的。只给一张空白表，人会：
    手打错字（「采纳」写成「采用」）→ COUNTIF 统计不出来 → 采纳率算错；
    不知道已填多少 → 中途放弃也不知道还剩多少。
    所以补：下拉选项、筛选、自动重算区。

    放在生成器里而不是手工改 xlsx：重跑一次生成器就会覆盖，手工改动留不住。
    """
    from openpyxl.worksheet.datavalidation import DataValidation

    last = sheet.max_row

    # 1) 结论列只允许三个值，从源头杜绝错字
    validation = DataValidation(
        type="list",
        formula1='"采纳,修改,弃用"',
        allow_blank=True,
        showDropDown=False,  # openpyxl 语义与 Excel 相反：False 才是显示下拉
        error="只能填：采纳 / 修改 / 弃用",
        errorTitle="取值不合法",
        prompt="看完这条用例后选择：采纳 / 修改 / 弃用",
        promptTitle="人工复核结论",
    )
    sheet.add_data_validation(validation)
    validation.add(f"J2:J{last}")

    # 2) 要填的三列高亮，一眼看出该动哪里
    fill = PatternFill("solid", fgColor="FFF2CC")
    side = Side(style="thin", color="BFBFBF")
    for column in ("J", "K", "L"):
        cell = sheet[f"{column}1"]
        cell.fill = fill
        cell.font = Font(bold=True, size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(left=side, right=side, top=side, bottom=side)

    # 3) 筛选：按「建议处置」分组过，同类的一起填
    sheet.auto_filter.ref = f"A1:M{last}"

    # 4) 自动重算区
    start = stats.max_row + 2
    stats.cell(start, 1, "—— 复核进度（自动计算，不要手改）——").font = Font(bold=True, size=11)
    blocks = [
        ("已复核条数", f"=COUNTA(用例审核!J2:J{last})", "J 列非空即算已复核"),
        ("其中 采纳", f'=COUNTIF(用例审核!J2:J{last},"采纳")', "→ 用例保持原样"),
        ("其中 修改", f'=COUNTIF(用例审核!J2:J{last},"修改")', "→ 改成[AI生成-人工修改]"),
        ("其中 弃用", f'=COUNTIF(用例审核!J2:J{last},"弃用")', "→ 删除，并补一条手写用例维持四类场景"),
        # 分母固定为 AI 生成总数：用「已复核数」会让只填了几条时的分率虚高
        ("采纳率", f"=IFERROR((B{start + 2}+B{start + 3})/B2,\"\")", "（采纳+修改）÷ AI 生成总数"),
        (
            "是否达标",
            f'=IF(B{start + 1}=0,"",IF(AND(B{start + 5}>=0.4,B{start + 5}<=0.7),'
            f'"达标（40%~70%）","当前不达标，需继续填或调整处置"))',
            "低于 20% 或高于 90% 扣 2 分",
        ),
        ("尚未复核", f"=B2-B{start + 1}", "填到 0 才算复核完成"),
    ]
    for offset, (label, formula, note) in enumerate(blocks, start=1):
        stats.cell(start + offset, 1, label).font = Font(bold=(label == "采纳率"))
        cell = stats.cell(start + offset, 2, formula)
        if label == "采纳率":
            cell.number_format = "0.0%"
        stats.cell(start + offset, 3, note)
    assert total == last - 1, f"用例数 {total} 与表行数 {last} 不一致"


if __name__ == "__main__":
    import sys

    main(force="--force" in sys.argv)
    main()
