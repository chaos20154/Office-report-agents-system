#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""md_lint.py — 轻量 Markdown 格式检查。
检查: 标题跳级 / 表格列数不一致 / 代码围栏未闭合 / TODO 占位残留。
用法: python md_lint.py <file.md>  退出码 0=干净, 1=有问题
"""
import sys, re

def main(path):
    lines = open(path, encoding="utf-8-sig").read().splitlines()
    issues = []
    last_level = 0
    in_fence = False
    fence_marker = None
    table_cols = None

    for no, line in enumerate(lines, 1):
        s = line.strip()
        # 代码围栏
        m = re.match(r"^(```|~~~)", s)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence, fence_marker = False, None
            continue
        if in_fence:
            continue
        # 标题
        hm = re.match(r"^(#{1,6})\s", s)
        if hm:
            lvl = len(hm.group(1))
            if last_level and lvl > last_level + 1:
                issues.append(f"第{no}行: 标题跳级 (H{last_level} -> H{lvl}): {s[:30]}")
            last_level = lvl
            table_cols = None
            continue
        # 表格
        if s.startswith("|") and s.endswith("|"):
            cols = len([c for c in s.split("|")[1:-1]])
            if table_cols is None:
                table_cols = cols
            elif cols != table_cols:
                issues.append(f"第{no}行: 表格列数不一致 ({cols} vs {table_cols}): {s[:30]}")
            continue
        table_cols = None
        # TODO 残留
        if re.search(r"TODO|待补|占位|xxx|XXX", s):
            issues.append(f"第{no}行: 发现未完成占位: {s[:30]}")

    if in_fence:
        issues.append("文件末尾: 代码围栏未闭合")

    if issues:
        print(f"发现 {len(issues)} 个格式问题:")
        for i in issues:
            print(" - " + i)
        sys.exit(1)
    else:
        print("格式检查通过：标题层级正常、表格闭合、无 TODO 残留")
        sys.exit(0)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python md_lint.py <file.md>"); sys.exit(2)
    main(sys.argv[1])
