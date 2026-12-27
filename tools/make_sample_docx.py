# -*- coding: utf-8 -*-
"""生成 tests/data/formats/sample-table.docx，用于验证 DataAgent 的 docx 读取能力。"""
from pathlib import Path

from docx import Document

out = Path(__file__).resolve().parent.parent / "tests" / "data" / "formats" / "sample-table.docx"
out.parent.mkdir(parents=True, exist_ok=True)

doc = Document()
doc.add_heading("季度工作补充说明（docx 样例）", level=1)
doc.add_paragraph("本文件用于验证 DataAgent 可读取 Word 表格。")
table = doc.add_table(rows=1, cols=3)
table.style = "Table Grid"
hdr = table.rows[0].cells
hdr[0].text, hdr[1].text, hdr[2].text = "事项", "负责人", "状态"
for row in [("办公设备盘点", "孙七", "已完成"), ("团建活动组织", "李四", "进行中")]:
    cells = table.add_row().cells
    cells[0].text, cells[1].text, cells[2].text = row

doc.save(out)
print("created:", out)
