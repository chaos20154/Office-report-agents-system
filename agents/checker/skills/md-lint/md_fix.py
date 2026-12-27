#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""md_fix.py — Markdown 常见格式问题自动修正（实验四，Checker 自动修正能力）。

修正项（只做安全的机械修正，不改写正文内容）：
1. 删除每行末尾多余空格；
2. 标题前后补空行；
3. 标题跳级自动降级/升级为连续层级（如 H1 后直接 H4 -> H2）；
4. 表格前补空行；
5. 连续 3 个以上空行压缩为 1 个；
6. 文件末尾补换行。

用法:
    python md_fix.py <file.md>            # 原地修正
    python md_fix.py <file.md> --check    # 只检查不写入，退出码 1 表示存在可修正问题
"""
import re
import sys
from pathlib import Path


def fix_markdown(text: str) -> tuple[str, list[str]]:
    changes: list[str] = []
    lines = text.splitlines()

    # 1) 行尾空格
    stripped = [re.sub(r"[ \t]+$", "", line) for line in lines]
    if stripped != lines:
        changes.append("清理行尾空格")
    lines = stripped

    # 2)+3) 标题处理：前后空行 + 跳级修正
    fixed: list[str] = []
    last_level = 0
    in_fence = False
    for i, line in enumerate(lines):
        s = line.strip()
        if re.match(r"^(```|~~~)", s):
            in_fence = not in_fence
            fixed.append(line)
            continue
        hm = re.match(r"^(#{1,6})\s+(.*)$", s)
        if hm and not in_fence:
            level = len(hm.group(1))
            # 跳级修正：首个标题保持原级别；其后不得超过上一级 +1
            if last_level and level > last_level + 1:
                new_level = last_level + 1
                line = "#" * new_level + " " + hm.group(2)
                changes.append(f"第{i + 1}行标题跳级 H{level}->H{new_level}")
                level = new_level
            # 标题前补空行（文件开头除外）
            if fixed and fixed[-1].strip() != "":
                fixed.append("")
                changes.append(f"第{i + 1}行标题前补空行")
            fixed.append(line)
            # 标题后补空行（下一行存在且非空）
            if i + 1 < len(lines) and lines[i + 1].strip() != "":
                fixed.append("")
                changes.append(f"第{i + 1}行标题后补空行")
            last_level = level
            continue
        fixed.append(line)

    # 4) 表格前补空行
    final: list[str] = []
    in_fence = False
    for i, line in enumerate(fixed):
        s = line.strip()
        if re.match(r"^(```|~~~)", s):
            in_fence = not in_fence
        if s.startswith("|") and not in_fence and final and final[-1].strip() != "" and not final[-1].strip().startswith("|"):
            final.append("")
            changes.append(f"第{i + 1}行表格前补空行")
        final.append(line)

    # 5) 压缩连续空行
    collapsed: list[str] = []
    blank_run = 0
    for line in final:
        if line.strip() == "":
            blank_run += 1
            if blank_run <= 1:
                collapsed.append(line)
        else:
            blank_run = 0
            collapsed.append(line)

    result = "\n".join(collapsed).strip() + "\n"
    return result, changes


def main() -> None:
    if len(sys.argv) < 2:
        print("用法: python md_fix.py <file.md> [--check]", file=sys.stderr)
        sys.exit(2)
    path = Path(sys.argv[1])
    check_only = "--check" in sys.argv
    original = path.read_text(encoding="utf-8-sig")
    fixed, changes = fix_markdown(original)

    if check_only:
        if changes or fixed != original:
            print(f"发现 {len(changes)} 处可自动修正的格式问题：")
            for c in changes:
                print(" - " + c)
            sys.exit(1)
        print("无需修正。")
        sys.exit(0)

    if fixed == original:
        print("格式规范，无需修正。")
        sys.exit(0)

    path.write_text(fixed, encoding="utf-8")
    print(f"已自动修正 {len(changes)} 处：")
    for c in changes:
        print(" - " + c)
    print(f"输出: {path}")


if __name__ == "__main__":
    main()
