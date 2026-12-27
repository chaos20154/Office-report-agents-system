收到需求：基于 `tests/data/project-progress.csv` 输出本季度工作汇报，产出 Markdown 文档。

由于数据 CSV 的内容未随消息内联，数据统计环节需由 data-agent 先读取该文件；请确认路径在工作区内可读。分派计划如下：

| 步骤 | 承接 Agent | 输入 | 产出 |
|---|---|---|---|
| 1. 大纲 | planner | 汇报主题、数据文件路径 | 章节结构、每节要点、所需数据项清单 |
| 2. 数据统计 | data-agent | 数据项清单、`tests/data/project-progress.csv` | 结构化数据表（含字段口径说明） |
| 3. 撰稿 | writer | 大纲 + 数据表 | 完整 Markdown 季度汇报 |
| 4. 审核 | checker | Markdown 汇报 | 通过 / 需修改结论及具体意见 |
| 5. 汇总 | manager | 审核通过的稿件 | 最终汇报全文 + 过程说明 |

规则：每步单条指令、串行接力；第 4 步不通过时，manager 将意见回传 writer 重写，最多两轮；超时无响应即重发一次。

请确认数据文件可读性，我即刻向 planner 下发第 1 步任务。