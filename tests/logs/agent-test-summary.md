| 编号 | Agent | 测试目的 | 模型 | 耗时 | 状态 | 日志 |
|---|---|---|---|---|---|---|
| M-01 | manager | 需求接收与任务拆解 | deepseek-flash | 15.9 s | ok | logs/agent-manager-01.md |
| P-01 | planner | 生成汇报大纲与数据需求清单 | deepseek-flash | 5.3 s | ok | logs/agent-planner-01.md |
| D-01 | data-agent | 读取 CSV 并输出结构化统计 | deepseek-flash | 8.2 s | ok | logs/agent-data-agent-01.md |
| W-01 | writer | 依据大纲与数据撰写汇报片段 | deepseek-flash | 7.6 s | ok | logs/agent-writer-01.md |
| C-01 | checker | 审核完整性与 Markdown 格式 | deepseek-v4-pro | 121 s | ok | logs/agent-checker-01.md |
