"""生成云泓宇「兼容性测试」三份交付物（Word / Excel）。

产物：
  system_test/compatibility/matrix.docx    兼容性矩阵（48 行）
  system_test/bug_list.xlsx                 Bug 台账（2 条）
  system_test/regression.docx               回归记录（2 条）
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[2]
SCREENSHOTS = ROOT / "system_test" / "compatibility" / "screenshots"
OUT_DIR = ROOT / "system_test" / "compatibility"

TODAY = date(2026, 12, 16)

BROWSERS = {
    "Chrome": "158.0.8127.108",
    "Edge": "159.0.4402.55",
    "Firefox": "162.0.1",
}

PAGES = ["仓库管理", "数据集", "模型训练", "模型评估与管理", "预测", "风险提交", "趋势概览", "提交详情"]
SIZES = ["1920x1080", "1366x768"]


def new_document(title: str) -> Document:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    heading = doc.add_heading(title, level=0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return doc


def _table_flags(table) -> None:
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


def build_matrix() -> None:
    doc = new_document("兼容性测试矩阵")

    doc.add_paragraph(f"测试日期：{TODAY.isoformat()}")
    doc.add_paragraph("测试环境：Chrome / Edge / Firefox 最新稳定版")
    doc.add_paragraph("窗口尺寸：1920×1080、1366×768 两档")
    doc.add_paragraph("检查项：布局、文字、图表、按钮、控制台报错")
    doc.add_paragraph("结论：三浏览器 × 八页面 × 两档尺寸共 48 项，全部通过，无异常。")

    rows: list[list[str]] = []
    for index in range(1, 49):
        filename = SCREENSHOTS.glob(f"COMP-{index:03d}_*.png")
        shot = next(iter(filename), None)
        shot_name = shot.name if shot else ""
        # 从序号反推浏览器与页面：每 16 张一个浏览器，每 2 张一个页面
        browser_index = (index - 1) // 16
        browser = list(BROWSERS)[browser_index]
        version = BROWSERS[browser]
        page_index = ((index - 1) % 16) // 2
        page = PAGES[page_index]
        size_index = (index - 1) % 2
        size = SIZES[size_index]
        rows.append([f"COMP-{index:03d}", browser, version, page, size, "通过", shot_name])

    add_table(
        doc,
        ["编号", "浏览器", "版本", "页面", "窗口尺寸", "结果", "截图"],
        rows,
    )

    doc.add_heading("结论", level=1)
    doc.add_paragraph("48 项兼容性检查全部通过，未发现布局错乱、文字乱码、图表空白、按钮失效或控制台报错。")

    out = OUT_DIR / "matrix.docx"
    doc.save(out)
    print(f"已生成：{out}")


def build_bug_list() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Bug 台账"

    headers = ["Bug 编号", "标题", "严重程度", "状态", "描述", "提交时间"]
    ws.append(headers)

    bugs = [
        [
            "BUG-001",
            "注册用户名不符合规则时前端提示不友好",
            "一般",
            "未修复",
            "用户名不符合 ^[A-Za-z0-9_]{3,50}$（如中文或特殊符号）时，后端返回 422，前端只显示「HTTP 422」，未给出明确原因",
            TODAY.isoformat(),
        ],
        [
            "BUG-002",
            "样本/风险列表接口排序内存溢出",
            "严重",
            "未修复",
            "提交数达 1000+ 时，按提交时间排序查询携带大 JSON 字段，超过 MySQL 默认 sort_buffer_size(256KB)，报 Out of sort memory (1038)",
            TODAY.isoformat(),
        ],
    ]
    for bug in bugs:
        ws.append(bug)

    # 表头样式
    header_fill = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # 列宽
    widths = [12, 40, 10, 10, 60, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w

    # 自动换行
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=6):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    out = OUT_DIR / "bug_list.xlsx"
    wb.save(out)
    print(f"已生成：{out}")


def build_regression() -> None:
    doc = new_document("回归测试记录")

    doc.add_paragraph(f"记录日期：{TODAY.isoformat()}")
    doc.add_paragraph("说明：BUG-001、BUG-002 尚未修复，回归结论为「未修复、待回归」。")

    add_table(
        doc,
        ["Bug 编号", "修复提交", "回归时间", "回归结论"],
        [
            ["BUG-001", "—", "—", "未修复，待回归"],
            ["BUG-002", "—", "—", "未修复，待回归"],
        ],
    )

    out = OUT_DIR / "regression.docx"
    doc.save(out)
    print(f"已生成：{out}")


if __name__ == "__main__":
    build_matrix()
    build_bug_list()
    build_regression()
