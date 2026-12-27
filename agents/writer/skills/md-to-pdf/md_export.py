#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""md_export.py — Markdown 转带样式的 HTML（可在浏览器打印为 PDF）。
用法: python md_export.py <input.md>
优先用 markdown 库；没有就用 <pre> 原样展示，保证不报错。
"""
import sys, os, html

TEMPLATE = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<title>{title}</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;max-width:800px;margin:40px auto;line-height:1.8;color:#222;padding:0 20px}}
h1{{border-bottom:2px solid #333;padding-bottom:8px}} h2{{border-bottom:1px solid #aaa;margin-top:1.5em}}
table{{border-collapse:collapse;margin:1em 0}} td,th{{border:1px solid #888;padding:6px 14px}}
th{{background:#f0f0f0}} code{{background:#f4f4f4;padding:2px 4px}}
</style></head><body>
{body}
</body></html>"""

def main(src):
    if not os.path.exists(src):
        print("ERROR: 文件不存在: " + src); sys.exit(1)
    text = open(src, encoding="utf-8-sig").read()
    try:
        import markdown
        body = markdown.markdown(text, extensions=["tables"])
    except ImportError:
        body = "<pre style=\"white-space:pre-wrap\">" + html.escape(text) + "</pre>"
    out = os.path.splitext(src)[0] + ".html"
    title = os.path.basename(src)
    open(out, "w", encoding="utf-8").write(TEMPLATE.format(title=html.escape(title), body=body))
    print("OK -> " + out)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python md_export.py <汇报.md>"); sys.exit(1)
    main(sys.argv[1])
