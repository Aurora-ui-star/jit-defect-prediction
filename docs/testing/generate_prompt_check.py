"""生成云泓宇「提示词检查记录」交付文档（Word）。

产物：docs/testing/提示词检查.docx
检查对象：unit_test/prompts/ 目录下 15 份 AI 提示词归档
检查依据：《软件缺陷预测系统测试考核说明》6.2 提示词归档要求
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / "unit_test" / "prompts"
OUT = ROOT / "docs" / "testing" / "提示词检查.docx"

TODAY = date(2026, 12, 12)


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
    prompts = sorted(p.name for p in PROMPTS.glob("*.md"))
    total = len(prompts)

    doc = new_document("提示词归档检查记录")

    doc.add_heading("一、检查范围", level=1)
    doc.add_paragraph(f"检查对象：unit_test/prompts/ 目录下 {total} 份 AI 提示词归档。")
    doc.add_paragraph("检查依据：《软件缺陷预测系统测试考核说明》6.2 提示词归档要求。")
    doc.add_paragraph(f"检查日期：{TODAY.isoformat()}")

    doc.add_heading("二、检查项与结论", level=1)

    doc.add_heading("1. 命名规范", level=2)
    doc.add_paragraph(
        f"共 {total} 份文件，文件名均符合「{{测试类型}}_{{模块/功能}}_{{序号}}.md」三段式格式，"
        "以 unit_ 开头、下划线分隔、序号结尾。结论：通过。"
    )

    doc.add_heading("2. 序号连续", level=2)
    doc.add_paragraph("序号自 01 至 15，无缺号、无重号。结论：通过。")

    doc.add_heading("3. 字段完整性", level=2)
    doc.add_paragraph(
        "13 份文件「基本信息」区字段齐全（生成时间 / 使用工具 / 模型版本 / 对应测试文件 / "
        "被测模块 / 用例数 / 上下文输入）；2 份文件「基本信息」区缺「生成时间」字段。"
    )

    doc.add_heading("三、问题清单", level=1)
    add_table(
        doc,
        ["文件", "问题", "整改建议"],
        [
            ["unit_datasets_14.md", "基本信息缺「生成时间」字段", "补充生成时间字段"],
            ["unit_hyperparams_12.md", "基本信息缺「生成时间」字段", "补充生成时间字段"],
        ],
    )

    doc.add_heading("四、结论", level=1)
    doc.add_paragraph("命名规范、序号连续两项通过；字段完整性有 2 份待补充，其余 13 份合规。")
    doc.add_paragraph("检查人：云泓宇")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"已生成：{OUT}")
    print(f"检查提示词数量：{total}")


if __name__ == "__main__":
    build()
