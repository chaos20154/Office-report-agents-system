#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""md_export.py — Markdown 转带样式的 HTML，并可调用本机 Edge/Chrome 导出 PDF。

用法:
    python md_export.py <input.md>                 # 仅生成 HTML
    python md_export.py <input.md> --pdf          # 生成 HTML 并用 Edge/Chrome 打印为 PDF
    python md_export.py <input.md> --pdf --browser "C:\\path\\msedge.exe"

优先使用 markdown 库（支持表格）；没有则用 <pre> 原样展示，保证不报错。
"""
import argparse
import html
import os
import shutil
import subprocess
import sys
from pathlib import Path

TEMPLATE = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<title>{title}</title>
<style>
body{{font-family:"Microsoft YaHei","PingFang SC",sans-serif;max-width:820px;margin:40px auto;line-height:1.8;color:#222;padding:0 24px}}
h1{{border-bottom:2px solid #333;padding-bottom:8px}}
h2{{border-bottom:1px solid #aaa;margin-top:1.6em}}
h3{{margin-top:1.2em}}
table{{border-collapse:collapse;margin:1em 0;width:100%}}
td,th{{border:1px solid #888;padding:6px 12px;text-align:left}}
th{{background:#f0f0f0}}
code{{background:#f4f4f4;padding:2px 5px;border-radius:3px}}
blockquote{{border-left:4px solid #ccc;margin:1em 0;padding:4px 16px;color:#555;background:#fafafa}}
@page{{size:A4;margin:18mm 16mm}}
</style></head><body>
{body}
</body></html>"""

BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def render_html(src: Path) -> Path:
    text = src.read_text(encoding="utf-8-sig")
    try:
        import markdown  # type: ignore

        body = markdown.markdown(text, extensions=["tables", "fenced_code"])
        engine = "markdown"
    except ImportError:
        body = "<pre style=\"white-space:pre-wrap;font-family:inherit\">" + html.escape(text) + "</pre>"
        engine = "plain(未安装 markdown 库，表格以文本展示)"
    out = src.with_suffix(".html")
    out.write_text(TEMPLATE.format(title=html.escape(src.stem), body=body), encoding="utf-8")
    print(f"[export] HTML 已生成: {out}（渲染引擎: {engine}）")
    return out


def find_browser(explicit: str | None) -> str | None:
    if explicit and Path(explicit).exists():
        return explicit
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    for name in ("msedge", "chrome", "google-chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def export_pdf(html_path: Path, browser: str | None = None) -> Path | None:
    exe = find_browser(browser)
    if not exe:
        print("[export] 未找到 Edge/Chrome，无法自动导出 PDF；可手动用浏览器打开 HTML 后 Ctrl+P 另存为 PDF。")
        return None
    pdf_path = html_path.with_suffix(".pdf")
    file_url = html_path.resolve().as_uri()

    # 关键：独立临时 user-data-dir。若用户正开着 Edge/Chrome，不加该参数时
    # headless 打印会委托给已有浏览器进程并立即返回，PDF 可能不生成（实测踩坑）。
    import tempfile
    import time

    profile_dir = Path(tempfile.mkdtemp(prefix="md2pdf-browser-"))
    cmd = [
        exe,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile_dir}",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        file_url,
    ]
    print(f"[export] 调用浏览器打印 PDF: {exe}")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        print("[export] PDF 导出超时（120s）")
        return None

    # 浏览器可能在进程退出后仍在落盘：轮询等待文件出现且大小连续稳定
    last_size = -1
    stable = 0
    for _ in range(30):
        if pdf_path.exists() and pdf_path.stat().st_size > 0:
            size = pdf_path.stat().st_size
            if size == last_size:
                stable += 1
                if stable >= 2:
                    print(f"[export] PDF 已生成: {pdf_path}（{size // 1024} KB）")
                    return pdf_path
            else:
                stable = 0
                last_size = size
        time.sleep(0.5)

    print(f"[export] PDF 导出失败，退出码 {proc.returncode}")
    print((proc.stderr or "")[-500:])
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Markdown 转 HTML/PDF")
    parser.add_argument("input", help="输入 .md 文件")
    parser.add_argument("--pdf", action="store_true", help="同时导出 PDF（需要 Edge/Chrome）")
    parser.add_argument("--browser", default=None, help="浏览器可执行文件路径")
    args = parser.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"ERROR: 文件不存在: {src}", file=sys.stderr)
        sys.exit(1)

    html_path = render_html(src)
    if args.pdf:
        pdf = export_pdf(html_path, args.browser)
        sys.exit(0 if pdf else 2)


if __name__ == "__main__":
    main()
