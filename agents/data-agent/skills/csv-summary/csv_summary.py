#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""csv_summary.py — 读取 csv，输出汇报可用的 Markdown 数据摘要。
用法: python csv_summary.py <文件路径>
仅用标准库，无第三方依赖。
"""
import sys, csv, io
from collections import Counter

def main(path):
    # 兼容 utf-8-sig (Excel 导出的 csv) 和 gbk
    for enc in ("utf-8-sig", "gbk"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                rows = list(csv.reader(f))
            break
        except (UnicodeDecodeError, FileNotFoundError):
            continue
    else:
        print("ERROR: 文件读不到或编码无法识别: " + path)
        sys.exit(1)

    if not rows:
        print("ERROR: 文件为空")
        sys.exit(1)

    header, data = rows[0], rows[1:]
    n = len(data)
    print(f"# 数据摘要: {path}")
    print(f"- 数据行数: {n}")
    print(f"- 列名: {', '.join(header)}")
    print()

    num_hints = ("数", "额", "分", "率", "小时", "天", "元", "%")

    for i, col in enumerate(header):
        vals = [r[i].strip() for r in data if i < len(r) and r[i].strip() != ""]
        if not vals:
            continue
        # 分类列：去重后 <= 8 个取值
        uniq = Counter(vals)
        if len(uniq) <= 8:
            print(f"## 列 [{col}] 取值分布")
            print("| 取值 | 数量 |")
            print("|---|---|")
            for v, c in uniq.most_common():
                print(f"| {v} | {c} |")
            print()
        # 数值列
        elif any(h in col for h in num_hints):
            nums = []
            for v in vals:
                try:
                    nums.append(float(v.replace(",", "").replace("%", "")))
                except ValueError:
                    pass
            if nums:
                print(f"## 列 [{col}] 数值统计")
                print(f"- 合计: {sum(nums):.2f}")
                print(f"- 平均值: {sum(nums)/len(nums):.2f}")
                print(f"- 样本数: {len(nums)}")
                print()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python csv_summary.py <csv文件路径>")
        sys.exit(1)
    main(sys.argv[1])
