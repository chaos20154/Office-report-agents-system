---
name: csv-summary
description: 读取一个 csv/txt 数据文件，统计行数、分类列的取值分布，输出为 Markdown 表格。当需要把项目进度表、考勤表等原始数据整理成汇报可用的数据摘要时使用。
---

# csv-summary：把原始数据整理成汇报用表格

## 何时使用
用户或 manager 交给你一个 csv 文件路径（或桌面、workspace 里的数据文件），需要汇报里用到统计数字时。

## 怎么用
运行：
```
python "C:\Users\20154\.openclaw\agents\data-agent\workspace\skills\csv-summary\csv_summary.py" <数据文件路径>
```

脚本会打印：
1. 总行数
2. 每一列的列名
3. 分类列（取值较少的列）的取值计数表
4. 数值列的合计/平均值（如果列名里含"数/额/分/率/小时"等字样）

## 输出规则
- 把脚本输出原样转成 Markdown 表格交给上层，**不要自己心算或改写数字**
- 文件不存在或编码报错时，直接把报错原样返回，不要编造结果
- 数字一律保留脚本输出的原始精度
