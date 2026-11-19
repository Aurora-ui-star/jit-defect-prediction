"""CSV 与 XLSX 的互转。

导出沿用现有 CSV 拼装逻辑，再转成工作簿，避免为 Excel 复制一套列序；
导入则把工作簿第一张表转成 CSV 文本，复用 CSV 的校验与质量统计。
"""

from __future__ import annotations

import csv
import io

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font


def csv_text_to_xlsx(content: str, *, sheet_title: str = "数据") -> bytes:
    """把 CSV 文本转成 xlsx 字节流；首行加粗并冻结。"""
    rows = list(csv.reader(io.StringIO(content)))
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title[:31] or "数据"
    for row in rows:
        sheet.append(row)
    if sheet.max_row >= 1:
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def xlsx_to_csv_text(content: bytes) -> str:
    """读取 xlsx 第一张表并转成 CSV 文本；空工作簿返回空串。"""
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheet = workbook.active
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    for row in sheet.iter_rows(values_only=True):
        writer.writerow(["" if value is None else value for value in row])
    workbook.close()
    return buffer.getvalue()
