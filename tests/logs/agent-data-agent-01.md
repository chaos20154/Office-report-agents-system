# 测试日志 D-01 — data-agent

| 项目 | 内容 |
|---|---|
| 测试目的 | 读取 CSV 并输出结构化统计 |
| 执行时间 | 2026-12-27 18:58:30 |
| 模型 | deepseek-flash |
| 耗时 | 8.2 s |
| 运行状态 | ok |
| runId | 70a9fed1-de0b-4a31-b2ef-aba3acbd36e0 |

## 一、输入提示词

`	ext
请使用 csv-summary 技能读取下面这个 CSV 文件，把统计结果整理成 Markdown 表格输出，不要编造数字：
C:\Users\20154\DoubaoWork\chats\2026-11-05\new-chat\office-report-agents\tests\data\project-progress.csv
`

## 二、Agent 输出

数据来源：`C:\Users\20154\DoubaoWork\chats\2026-11-05\new-chat\office-report-agents\tests\data\project-progress.csv`

**数据行数：5 行；列名：项目名称、负责人、状态、完成度**

### 列 [项目名称] 取值分布

| 取值 | 数量 |
|---|---|
| OpenClaw多Agent实验 | 1 |
| 课程PPT制作 | 1 |
| 文献综述 | 1 |
| 期末论文 | 1 |
| 实验室值班 | 1 |

### 列 [负责人] 取值分布

| 取值 | 数量 |
|---|---|
| 张三 | 1 |
| 李四 | 1 |
| 王五 | 1 |
| 赵六 | 1 |
| 孙七 | 1 |

### 列 [状态] 取值分布

| 取值 | 数量 |
|---|---|
| 进行中 | 2 |
| 已完成 | 2 |
| 未开始 | 1 |

### 列 [完成度] 取值分布

| 取值 | 数量 |
|---|---|
| 100 | 2 |
| 60 | 1 |
| 30 | 1 |
| 0 | 1 |

**摘要：** 已完成 2 项，进行中 2 项，未开始 1 项（共 5 项）。
完成度分布：100 有 2 项，60、30、0 各 1 项。
未发现缺失值或读取异常。