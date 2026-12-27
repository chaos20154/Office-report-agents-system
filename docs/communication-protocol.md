# 多 Agent 通信协议（实验三）

## 1. 为什么需要显式通信

OpenClaw 的每次 `openclaw agent --agent <id>` 调用都是一个**独立会话**：Agent 之间默认不共享内存，也不能直接互相调用。因此本实验在 OpenClaw 运行时之上实现了一层**文件型消息总线（Message Bus）+ 编排器（Orchestrator）**：

- 编排器按固定工作流，把上游 Agent 的输出包装成**消息信封**，通过 `openclaw agent` CLI 投递给下游 Agent；
- 每条消息同时写入 JSONL 台账和接收方 `inbox/` 目录，Agent 回复写入发送方 `outbox/`，形成完整的发送/接收审计记录；
- Agent 本身只负责"读消息正文 → 思考 → 输出 Markdown"，不感知总线实现，职责单一。

这是经典的**消息传递 / 黑板模式**：Agent 之间不直接引用对方，只通过约定的消息类型协作，便于测试、回放和替换实现（例如把文件总线换成 Redis/RabbitMQ）。

## 2. 消息信封字段

每条消息序列化为一个 JSON 对象（`runs/<run-id>/messages.jsonl`，一行一条）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `msg_id` | string | 消息编号，如 `M-001`，全局递增 |
| `run_id` | string | 一次端到端协作的编号，同一流程共用 |
| `timestamp` | string | 发送时间（ISO8601 带时区） |
| `sender` | string | 发送方 Agent id；`user` 表示用户输入 |
| `receiver` | string | 接收方 Agent id |
| `msg_type` | string | 消息类型，见下表 |
| `subject` | string | 一句话主题 |
| `correlation_id` | string | 关联编号，同一次协作的所有消息相同，用于串链追踪 |
| `in_reply_to` | string \| null | 回复的原消息 `msg_id`，构成消息线程 |
| `payload` | string | 消息正文（Markdown） |
| `artifacts` | string[] | 附带产物文件路径（预留） |
| `status` | string | `sent` → `delivered` → `replied` |

## 3. 消息类型与流转

| 类型 | 发送方 → 接收方 | 含义 |
|---|---|---|
| `USER_TASK` | user → manager | 用户下达任务 |
| `TASK_ASSIGN` | manager → planner | 经理分派，附拆解计划 |
| `DATA_REQUEST` | planner → data-agent | 数据需求（含文件路径与指标） |
| `DATA_RESULT` | data-agent → planner | 结构化统计结果 |
| `OUTLINE_HANDOFF` | planner → writer | 定稿大纲 + 数据交接 |
| `DRAFT_HANDOFF` | writer → checker | 初稿/修订稿提交审核 |
| `REVIEW_RESULT` | checker → writer / manager | 审核意见（驳回时给 writer，通过后给 manager） |
| `FINAL_REPORT` | manager → user | 最终汇总交付（Manager 的最后一条回复） |

## 4. 目录布局

```
runs/<run-id>/
├── messages.jsonl          # 全部消息台账（只追加，审计/回放用）
├── events.jsonl            # 通信事件流（SENT/RECEIVED/REPLY/REVISION_LOOP...）
├── collaboration-log.md    # 人类可读的完整协作日志（含每封消息与回复）
├── collaboration-log.csv   # 消息级表格记录（可用 Excel 打开）
├── summary.json            # 运行摘要：结论、修订轮次、每步模型与耗时
├── final-report.md         # Manager 最终交付
├── writer-draft.md         # Writer 最终稿件
├── inbox/<agent>/<msg_id>.json   # 各 Agent 的收件箱（消息副本）
├── outbox/<agent>/<msg_id>-reply.md  # 各 Agent 的回复存档
├── prompts/<step>-<msg_id>.txt       # 实际发给 CLI 的完整提示词
└── raw/<step>-<msg_id>.json           # OpenClaw CLI 原始 JSON 返回
```

## 5. 运行方式

在仓库根目录：

```powershell
# 离线演练：不调用模型，验证通信链路、修订循环与日志生成
python -m orchestrator --mock
python -m orchestrator --mock --mock-reject-once

# 真实运行：调用本机 OpenClaw 的 5 个 Agent（需 DeepSeek 余额）
$env:Path = "D:\develop\node.js;" + $env:Path   # 仅本机 Node 不在 PATH 时需要
python -m orchestrator --run-id real-collab-01
```

常用参数：`--task "..."` 自定义任务、`--data-file <csv>` 更换数据、`--timeout 300` 单轮超时。

## 6. 与 OpenClaw 原生能力的关系

- `openclaw agents team create` 是官方的**预设团队脚手架**（coordinator + specialists），偏交互式创建，团队流程由模型自主决定，难以保证固定的"大纲→数据→撰稿→审核"链路和逐消息审计；
- OpenClaw 也支持 `sessions_spawn` 子 Agent 调用和 `--channel a2a`（Agent-to-Agent 协议），属于模型驱动的自主路由；
- 本实验选择**显式消息总线 + 确定性工作流**，因为课程要求"所有 Agent 间消息发送/接收记录"和"时序图"，显式编排可复现、可测试、日志完整；同一套消息信封未来可无缝替换为 A2A/子 Agent 实现。
