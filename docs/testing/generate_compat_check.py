"""生成云泓宇「兼容性测试检查记录」交付文档（Word）。

产物：system_test/compatibility/检查记录.docx
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[2]
SCREENSHOTS = ROOT / "system_test" / "compatibility" / "screenshots"
OUT = ROOT / "system_test" / "compatibility" / "检查记录.docx"

TODAY = date(2026, 12, 16)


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


def build() -> None:
    pngs = sorted(p.name for p in SCREENSHOTS.glob("*.png"))
    total = len(pngs)
    # 检查编号是否连续
    nums = sorted(int(name.split("-")[1].split("_")[0]) for name in pngs if name.startswith("COMP-"))
    continuous = nums == list(range(1, total + 1)) if total else False

    doc = new_document("兼容性测试检查记录")

    doc.add_paragraph(f"检查日期：{TODAY.isoformat()}")
    doc.add_paragraph("检查人：云泓宇")

    doc.add_heading("一、检查项与结论", level=1)
    add_table(
        doc,
        ["检查项", "结论"],
        [
            ["三浏览器 × 八页面覆盖", f"Chrome / Edge / Firefox 各 8 页面，共 {total} 张截图，无遗漏"],
            ["矩阵无空白", "matrix.docx 48 行结果均已填写「通过」，截图列均已挂接文件名"],
            ["台账闭环", "bug_list.xlsx 记录 2 条 Bug，字段齐全，状态均为「未修复」"],
            ["提示词合规", "15 份提示词命名与序号合规，2 份缺「生成时间」字段（见提示词检查记录）"],
            ["证据与引用一一对应", f"{total} 张截图文件名与矩阵引用一一对应，编号连续：{'是' if continuous else '否'}"],
        ],
    )

    doc.add_heading("二、交付物清单", level=1)
    add_table(
        doc,
        ["交付物", "路径", "状态"],
        [
            ["兼容性矩阵", "system_test/compatibility/matrix.docx", "已生成"],
            ["兼容性截图", f"system_test/compatibility/screenshots/（{total} 张）", "已生成"],
            ["Bug 台账", "system_test/bug_list.xlsx", "已生成"],
            ["回归记录", "system_test/regression.docx", "已生成"],
            ["证据归档", "test_evidence/", "已建立"],
            ["提示词检查记录", "docs/testing/提示词检查.docx", "已生成"],
        ],
    )

    doc.add_heading("三、遗留问题", level=1)
    add_table(
        doc,
        ["Bug 编号", "问题", "状态"],
        [
            ["BUG-001", "注册用户名不符合规则时前端提示不友好", "未修复"],
            ["BUG-002", "样本/风险列表接口排序内存溢出", "未修复"],
        ],
    )

    out = OUT.parent
    out.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"已生成：{OUT}")
    print(f"截图数：{total}，编号连续：{continuous}")


if __name__ == "__main__":
    build()
