# 实验三协作运行日志归档

本目录保存两次**真实调用 OpenClaw 模型**的多 Agent 协作运行（`python -m orchestrator`）。

## 1. `real-collab-04-pass/`：主流程（一次审核通过）

7 次 Agent 交接，Writer 修订 0 轮，Checker 初审结论 `pass`，Manager 汇总交付。

| 文件 | 内容 |
|---|---|
| `collaboration-log.md` | **完整协作日志**：每封消息的发件人/收件人/类型/时间/正文，以及接收方回复、模型、耗时 |
| `collaboration-log.csv` | 消息级表格（Excel 可直接打开） |
| `messages.jsonl` | 消息台账（一行一封消息，含完整信封字段） |
| `events.jsonl` | 通信事件流（SENT / RECEIVED / AGENT_START / AGENT_REPLY / WORKFLOW_END） |
| `inbox/<agent>/` | 各 Agent 收件箱（每封消息一个 JSON） |
| `outbox/<agent>/` | 各 Agent 回复存档（Markdown） |
| `prompts/` | 实际发送给 `openclaw agent` CLI 的完整提示词 |
| `raw/` | OpenClaw CLI 原始 JSON 返回（含 runId、模型元数据） |
| `summary.json` | 运行摘要：结论、修订轮次、每步模型与耗时 |
| `final-report.md` | Manager 最终交付（含完整汇报） |
| `writer-draft.md` | Writer 最终稿件 |

## 2. `real-collab-02-revision-loop/`：审核驳回 → 修订 → 复审循环示例

9 次交接，Checker 初审 `需修改`（指出缺章与占位符问题）→ Writer 修订 → Checker 复审。
该运行同时用于复现和记录调试报告中的"流程范围不一致"问题（详见 `docs/debug-report.md` 第 2.1 节）。

> 说明：第二次复审仍提出了占位符相关意见，因此该运行的最终状态为 `reject`；编排器按"最多一轮修订"策略继续由 Manager 汇总，保证流程完整。修复 Writer 写作范围与占位符策略后，`real-collab-04` 一次通过。

## 3. 复现方式

```powershell
# 离线演练（不调用模型，含驳回循环）
python -m orchestrator --mock
python -m orchestrator --mock --mock-reject-once

# 真实运行（默认 deepseek-flash、thinking=off，约 1 分钟）
$env:Path = "D:\develop\node.js;" + $env:Path   # 仅本机需要
python -m orchestrator --run-id my-run
```

新运行产物默认写入仓库根目录 `runs/<run-id>/`（已被 `.gitignore` 排除），确认后可像本目录一样归档到 `tests/logs/collaboration/`。
