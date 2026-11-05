"""把 docs/本周分工.md 转成 Word（标题、表格、项目符号、行内粗体/代码）。"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else r"docs\本周分工.md")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else r"docs\本周分工.docx")


def add_runs(paragraph, text: str, *, base_bold: bool = False) -> None:
    text = text.replace("\\|", "|")
    for token in re.split(r"(\*\*.+?\*\*|`[^`]+`)", text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            paragraph.add_run(token[2:-2]).bold = True
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.color.rgb = RGBColor(0xB0, 0x30, 0x50)
        else:
            paragraph.add_run(token).bold = base_bold


def shade(cell, color: str = "DCE6F1") -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(
        tcPr.makeelement(
            qn("w:shd"), {qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): color}
        )
    )


def is_table_line(line: str) -> bool:
    return line.strip().startswith("|")


def is_separator(line: str) -> bool:
    body = line.strip().strip("|").replace("|", "").replace(" ", "")
    return bool(body) and set(body) <= {"-", ":"}


def main() -> None:
    lines = io.open(SRC, encoding="utf-8").read().splitlines()
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    for name, size in (
        ("Normal", 10.5),
        ("Heading 1", 18),
        ("Heading 2", 15),
        ("Heading 3", 12.5),
        ("Heading 4", 11),
    ):
        style = doc.styles[name]
        style.font.name = "Microsoft YaHei"
        style.font.size = Pt(size)
        style.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if is_table_line(line) and index + 1 < len(lines) and is_separator(lines[index + 1]):
            rows = []
            while index < len(lines) and is_table_line(lines[index]):
                if not is_separator(lines[index]):
                    rows.append([c.strip() for c in lines[index].strip().strip("|").split("|")])
                index += 1
            width = max(len(r) for r in rows)
            table = doc.add_table(rows=len(rows), cols=width)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for r, cells in enumerate(rows):
                for c in range(width):
                    cell = table.cell(r, c)
                    cell.text = ""
                    paragraph = cell.paragraphs[0]
                    add_runs(paragraph, cells[c] if c < len(cells) else "", base_bold=(r == 0))
                    for run in paragraph.runs:
                        run.font.size = Pt(9)
                    if r == 0:
                        shade(cell)
            doc.add_paragraph()
            continue

        if line.startswith("#### "):
            doc.add_heading(line[5:], level=4)
        elif line.startswith("### "):
            doc.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("> "):
            run = doc.add_paragraph().add_run(line[2:])
            run.italic = True
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        elif line.startswith("- "):
            add_runs(doc.add_paragraph(style="List Bullet"), line[2:])
        elif line.strip() == "---":
            pass
        elif line.strip():
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_runs(paragraph, line)
        index += 1

    doc.save(OUT)
    print(f"已生成 {OUT}")


if __name__ == "__main__":
    main()
