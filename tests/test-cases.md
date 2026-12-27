# 测试用例与结果总表

- 测试时间：2026-12-27
- 测试环境：Windows 11、Node.js v26.13.0、OpenClaw 2026.10.10、Python 3.13.16
- 模型：DeepSeek（`deepseek-flash` / `deepseek-v4-pro`，OpenAI 兼容协议）
- 日志位置：`tests/logs/`；Agent 对话日志为 Markdown（含输入提示词、完整输出、模型、耗时、runId），原始 JSON 为 `*.raw.json`

## 一、Agent 对话测试用例

| 编号 | Agent | 测试目的 | 输入（摘要） | 预期输出 | 实际结果 | 结论 | 日志 |
|---|---|---|---|---|---|---|---|
| M-01 | ManagerAgent | 需求接收与任务拆解 | “写一份 2026 Q3 技术部工作汇报，先做任务拆解” | 复述需求，输出 planner→data→writer→checker 的步骤表、每步交付物，并澄清缺失信息 | 输出 7 步计划表（含负责角色、交接物、最多返修两轮），并主动询问数据路径与汇报对象，耗时 15.9s | ✅ 通过 | [agent-manager-01.md](logs/agent-manager-01.md) |
| P-01 | PlannerAgent | 生成大纲与数据需求清单 | “为 Q3 技术部汇报生成大纲并列出数据需求” | 标准章节大纲 + 末尾【数据需求清单】 | 输出七章大纲（引言/概述/成果/进度/问题/计划/数据清单），数据清单按项目、产出、考勤、成果、计划五类列出，耗时 5.3s | ✅ 通过 | [agent-planner-01.md](logs/agent-planner-01.md) |
| D-01 | DataAgent | 读取 CSV 并结构化输出 | 读取 `project-progress.csv` 并用 csv-summary 统计 | 行数、状态分布等 Markdown 表格，数字与文件一致 | 输出 5 行数据、状态分布（进行中2/已完成2/未开始1）及完成度分布，并给出文字摘要，耗时 8.2s | ✅ 通过 | [agent-data-agent-01.md](logs/agent-data-agent-01.md) |
| W-01 | WriterAgent | 按大纲+数据撰写片段 | 粘贴大纲与 5 项项目数据，要求写“重点工作成果” | 规范 Markdown 片段，数字与给定数据一致，不编造 | 输出含进度总览表、已完成/进行中/未开始分类的完整章节，并落盘 `tests/artifacts/writer-output-重点工作成果.md`，耗时 7.6s | ✅ 通过 | [agent-writer-01.md](logs/agent-writer-01.md) |
| C-01 | CheckerAgent | 审核完整性与格式 | 读取 `report-good.md` 并按清单审核 | 输出“通过/需修改”+具体意见 | 结论“审核结果：通过”，逐条核对完整性、数据一致性、格式（md-lint）、可读性，耗时 121s（v4-pro） | ✅ 通过 | [agent-checker-01.md](logs/agent-checker-01.md) |

> 复跑方法：在仓库根目录执行 `pwsh -File tests/run-agent-tests.ps1 -Force`（不加 `-Force` 会跳过已有原始日志的用例）。首轮 D/W/C 曾因 DeepSeek 账户余额不足中断，充值后重跑全部通过。

## 二、Skill 脚本测试用例（不依赖大模型，可重复回归）

| 编号 | 对应 Agent | 测试目的 | 输入 | 预期 | 实际退出码 | 结论 | 日志 |
|---|---|---|---|---|---|---|---|
| DATA-01 | DataAgent | 正常项目进度表统计 | `project-progress.csv`（5 行） | 输出行数、列名、状态分布（进行中2/已完成2/未开始1） | 0 | ✅ 通过 | [skill-DATA-01.log](logs/skill-DATA-01.log) |
| DATA-02 | DataAgent | 数值列合计与均值 | `weekly-tasks.csv`（5 行，含工时） | 输出工时合计 30、均值 6.00 | 0 | ✅ 通过 | [skill-DATA-02.log](logs/skill-DATA-02.log) |
| DATA-03 | DataAgent | 异常输入：文件不存在 | `not-exist.csv` | 打印 ERROR 并以退出码 1 结束，不编造数据 | 1 | ✅ 通过 | [skill-DATA-03.log](logs/skill-DATA-03.log) |
| CHECK-01 | CheckerAgent | 合规文档应通过 | `report-good.md` | “格式检查通过”，退出码 0 | 0 | ✅ 通过 | [skill-CHECK-01.log](logs/skill-CHECK-01.log) |
| CHECK-02 | CheckerAgent | 问题文档应检出 3 类问题 | `report-bad.md` | 检出标题跳级、表格列数不一致、TODO 残留，退出码 1 | 1 | ✅ 通过 | [skill-CHECK-02.log](logs/skill-CHECK-02.log) |
| WRITE-01 | WriterAgent | Markdown 导出 HTML | `report-good.md` | 生成同名 `.html`（浏览器可打印为 PDF），退出码 0 | 0 | ✅ 通过 | [skill-WRITE-01.log](logs/skill-WRITE-01.log) |

脚本用例汇总：[skill-test-summary.md](logs/skill-test-summary.md)

## 三、测试结论

1. **5 个 Agent 的对话用例全部通过**：ManagerAgent 完成需求拆解、PlannerAgent 输出大纲与数据清单、DataAgent 准确统计 CSV、WriterAgent 按数据撰写成稿、CheckerAgent 给出通过结论，完整对话与耗时见 `tests/logs/agent-*-01.md`；
2. **3 个 Skill 的 6 个脚本用例全部通过**，覆盖正常、数值、异常输入与合规/违规文档，可重复自动化回归（`tests/run-tests.ps1`）；
3. WriterAgent 生成的汇报片段已留存为 `tests/artifacts/writer-output-重点工作成果.md`，作为可检查的输出产物；
4. Agent 对话测试由 `tests/run-agent-tests.ps1` 驱动，原始 JSON（含 runId、模型、token 用量）保存在 `tests/logs/*.raw.json`，可复现、可审计。
