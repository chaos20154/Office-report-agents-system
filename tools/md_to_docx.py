#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md_to_docx.py — 把实验文档批量转换为 Word（.docx）。

依赖：pypandoc-binary（自带 pandoc）、python-docx。
用法：
    python tools/md_to_docx.py
转换结果输出到 docs/docx/。

说明：
- 体系结构图在 Markdown 中引用 SVG（GitHub 渲染），转 Word 时自动替换为高清 PNG；
- 转换后统一把正文与标题的东亚字体设为“微软雅黑”，避免中文回退字体不一致。
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pypandoc
from docx import Document
from docx.oxml.ns import qn

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
OUT = DOCS / "docx"

JOBS = [
    ("architecture-analysis-report.md", "架构分析报告.docx"),
    ("final-experiment-report.md", "最终实验报告.docx"),
    ("deployment.md", "系统部署文档.docx"),
    ("system-development.md", "系统开发文档.docx"),
    ("architecture-diagram.md", "体系结构图.docx"),
    ("demo-script.md", "演示视频脚本与录屏分镜.docx"),
    ("debug-report.md", "调试报告.docx"),
    ("communication-protocol.md", "多Agent通信协议.docx"),
    ("sequence-diagram.md", "多Agent协作时序图.docx"),
]


def set_east_asian_font(docx_path: Path) -> None:
    doc = Document(str(docx_path))

    def _set_on_element(rpr) -> None:
        if rpr is None:
            return
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = rpr.makeelement(qn("w:rFonts"), {})
            rpr.insert(0, rfonts)
        rfonts.set(qn("w:eastAsia"), "微软雅黑")

    # 样式（Normal/Heading/Title 等）
    for style in doc.styles:
        try:
            _set_on_element(style.element.get_or_add_rPr())
        except Exception:  # noqa: BLE001
            pass

    # 段落与表格中的实际 run
    def _walk_paragraphs(paragraphs):
        for p in paragraphs:
            for run in p.runs:
                _set_on_element(run._element.get_or_add_rPr())

    _walk_paragraphs(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                _walk_paragraphs(cell.paragraphs)

    doc.save(str(docx_path))


def convert(src_md: Path, dst_docx: Path) -> None:
    text = src_md.read_text(encoding="utf-8")
    # Word 对 SVG 兼容不稳定：结构图替换为 2x PNG
    text = text.replace("architecture-diagram.svg", "architecture-diagram.png")

    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as tmp:
        tmp.write(text)
        tmp_md = Path(tmp.name)

    try:
        pypandoc.convert_file(
            str(tmp_md), "docx", outputfile=str(dst_docx),
            extra_args=[
                "--toc", "--toc-depth=2",
                "--metadata=lang:zh-CN",
                "--metadata=toc-title:目录",
                f"--resource-path={DOCS}{';'}{REPO}",
            ],
        )
    finally:
        tmp_md.unlink(missing_ok=True)

    set_east_asian_font(dst_docx)
    print(f"[OK] {dst_docx.name}  ({dst_docx.stat().st_size // 1024} KB)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for src_name, dst_name in JOBS:
        src = DOCS / src_name
        if not src.exists():
            print(f"[SKIP] 缺少 {src_name}")
            continue
        convert(src, OUT / dst_name)


if __name__ == "__main__":
    main()
