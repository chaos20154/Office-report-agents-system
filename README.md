# 基于 OpenClaw 的多 AI Agent 智能办公协作系统

软件体系结构研究生实验交付仓库，覆盖**实验二：单 Agent 开发**与**实验三：多 Agent 协作**。

## 1. 系统简介

本系统在 **Node 版 OpenClaw 2026.10.10**（非指导书所描述的 Python 版）上实现，包含 5 个职责明确的 Agent：

| Agent | 职责 | 行为定义 | 专用 Skill |
|---|---|---|---|
| ManagerAgent | 接收汇报需求，拆解为任务计划并分派 | `agents/manager/AGENTS.md` | — |
| PlannerAgent | 生成汇报大纲与数据需求清单 | `agents/planner/AGENTS.md` | — |
| DataAgent | 读取本地 CSV/TXT，输出结构化统计数据 | `agents/data-agent/AGENTS.md` | `csv-summary` |
| WriterAgent | 依据大纲与数据撰写 Markdown 汇报片段 | `agents/writer/AGENTS.md` | `md-to-pdf` |
| CheckerAgent | 审核完整性、数据一致性与 Markdown 格式 | `agents/checker/AGENTS.md` | `md-lint` |

## 2. 架构说明：Agent 的“代码”由什么组成

OpenClaw 采用**声明式 Agent 架构**，与传统“编写 Python 类”的方式不同：

1. **行为层（Prompt 代码）**：每个 Agent 工作区中的 `AGENTS.md`，定义角色、输入输出格式、工作规则与边界；
2. **配置层（实例化代码）**：`~/.openclaw/openclaw.json` 的 `agents.entries` 注册记录（本仓库 `config/openclaw.agents.json` 为脱敏片段）；
3. **能力层（工具代码）**：`agents/<id>/skills/` 下的 `SKILL.md`（技能说明书）+ Python 脚本（实际计算逻辑，含注释）。

Agent 运行时由大模型（DeepSeek，`deepseek-v4-pro` / `deepseek-flash`）作为推理引擎，按 `AGENTS.md` 的约定调用 Skill 脚本与内置工具完成任务。

```
用户需求
   │
   ▼
ManagerAgent（拆解任务）
   │
   ├──► PlannerAgent（大纲 + 数据需求）
   ├──► DataAgent（csv-summary 统计数据）
   ├──► WriterAgent（按大纲+数据写稿，md-to-pdf 导出）
   └──► CheckerAgent（md-lint 机器检查 + 内容审核）
```

> 实验二阶段各 Agent 独立测试，Writer 的上游输入由测试用例手动提供；**实验三**通过 `orchestrator/` 消息总线把 5 个 Agent 串联为自动协作流程，见 [第 5.4 节](#54-多-agent-协作流程实验三)。

## 3. 目录结构

```
office-report-agents/
├── agents/                  # 5 个 Agent 的行为定义与技能代码
│   ├── manager/AGENTS.md
│   ├── planner/AGENTS.md
│   ├── data-agent/AGENTS.md + skills/csv-summary/
│   ├── writer/AGENTS.md    + skills/md-to-pdf/
│   └── checker/AGENTS.md   + skills/md-lint/
├── config/
│   └── openclaw.agents.json # 脱敏后的注册配置片段
├── tests/
│   ├── data/                # 模拟办公数据与测试文档
│   ├── prompts/             # 5 个 Agent 的测试提示词
│   ├── run-tests.ps1        # Skill 脚本用例一键回归
│   ├── run-agent-tests.ps1  # Agent 对话用例一键回归（CLI）
│   ├── test-cases.md        # 测试用例总表
│   └── logs/                # 全部运行日志（含输入、输出、耗时、结论）
├── orchestrator/           # 实验三：消息总线 + 协作工作流编排器（Python 标准库）
├── runs/                   # 实验三每次协作运行的本地产物（.gitignore 排除，归档见 tests/logs/collaboration）
└── docs/
    ├── screenshots/         # 配置截图、UI 对话截图
    ├── communication-protocol.md  # 多 Agent 通信协议说明
    ├── sequence-diagram.md  # 协作时序图（Mermaid，GitHub 可渲染）
    ├── debug-report.md      # 调试报告（问题、解决方法、优化措施）
    └── debug-evidence/      # 调试报告引用的真实错误证据
```

## 4. 运行环境

- Windows 11 + Node.js v26.13.0（OpenClaw 要求 Node ≥24.16 或 ≥26.1）
- OpenClaw CLI 2026.10.10，Gateway 监听 `http://127.0.0.1:18789`
- Python 3.13（仅标准库，Skill 脚本无需 pip 安装依赖）
- DeepSeek API（`https://api.deepseek.com`，OpenAI 兼容协议）

## 5. 快速复现

### 5.1 运行 Skill 脚本测试（无需大模型，秒级）

```powershell
pwsh -File tests/run-tests.ps1
```

### 5.2 运行 Agent 对话测试（需要 Gateway 与模型 API）

```powershell
# 确保 Gateway 已启动
openclaw gateway status
# 执行全部 Agent 用例，日志写入 tests/logs/
pwsh -File tests/run-agent-tests.ps1 -Force
```

### 5.3 在网页 UI 中手动测试

浏览器打开 `http://127.0.0.1:18789/`，在 Agent 切换器中选择对应角色，粘贴 `tests/prompts/` 下的提示词。

### 5.4 多 Agent 协作流程（实验三）

```powershell
# 离线演练：不调用大模型，验证通信链路、审核驳回-修订循环与日志生成
python -m orchestrator --mock
python -m orchestrator --mock --mock-reject-once

# 真实协作：manager→planner→data-agent→planner→writer→checker→manager
# 需 Gateway 运行且 DeepSeek 余额充足；产物在 runs/<run-id>/
python -m orchestrator --run-id real-collab-01
```

每次运行生成：`messages.jsonl`（全部消息台账）、`events.jsonl`（通信事件）、`inbox/`+`outbox/`（收发件箱）、`collaboration-log.md`（完整对话日志）、`collaboration-log.csv`、`summary.json`、`final-report.md`。协议与时序见 [`docs/communication-protocol.md`](docs/communication-protocol.md)、[`docs/sequence-diagram.md`](docs/sequence-diagram.md)。

**已归档的真实运行日志**：[`tests/logs/collaboration/`](tests/logs/collaboration/)
- `real-collab-04-pass/`：7 次交接、初审通过的主流程（含每封消息的收发记录、提示词与 CLI 原始返回）；
- `real-collab-02-revision-loop/`：驳回 → 修订 → 复审的循环示例。

**实验三交付物对照**：

| 要求 | 交付位置 |
|---|---|
| 多 Agent 通信代码（5 个 Agent 增加通信功能） | `orchestrator/`（消息总线、CLI 封装、工作流、日志渲染）+ 5 份 `agents/*/AGENTS.md` 的"多 Agent 通信协议"章节 |
| 完整协作流程日志（所有消息发送/接收记录） | `tests/logs/collaboration/real-collab-04-pass/collaboration-log.md` 与 `messages.jsonl`、`inbox/`、`outbox/` |
| 多 Agent 协作时序图 | `docs/sequence-diagram.md`（Mermaid，GitHub 直接渲染；另附 `.mmd` 源文件） |
| 调试报告（问题、解决、优化） | `docs/debug-report.md`（超时现场证据见 `docs/debug-evidence/`） |

### 5.5 完整智能办公协作系统（实验四）

在实验三链路上增加：自然语言需求解析、多格式数据（CSV/TXT/DOCX）、本地 HTTP 企业数据接口、数据校验与统计、Markdown→PDF 导出、Checker 格式自动修正与详细审核报告、模型故障切换与降级兜底。

```powershell
# 数据层 20 项自测（无需大模型）
python tests/test-data-tools.py

# 场景一：技术部 2026 Q2（项目进度+考勤+成果，Markdown + PDF）
python -m orchestrator --scenario tech-q2

# 场景二：行政部 2026 Q1（突出行政服务满意度，Markdown）
python -m orchestrator --scenario admin-q1

# 离线演练（不调用模型，验证工具与 PDF）
python -m orchestrator --mock --scenario tech-q2

# 或一键脚本（自动处理本机 Node PATH）
.\scripts\run-scenario.ps1 -Scenario tech-q2
```

- 最终产物：`outputs/tech-q2/`（含 PDF）、`outputs/admin-q1/`；
- 运行时控制台输出**实时中文进度面板**（交接、Agent 耗时、数据接口/校验、工具与 PDF 导出），底层事件仍完整写入 `events.jsonl`；
- 归档运行证据：`tests/logs/scenarios/tech-q2/`、`tests/logs/scenarios/admin-q1/`（协作日志、消息台账、审核报告、成稿与 PDF）；
- 系统开发文档：[`docs/system-development.md`](docs/system-development.md)；部署说明：[`docs/deployment.md`](docs/deployment.md)；演示视频分镜：[`docs/demo-script.md`](docs/demo-script.md)。

**实验四交付物对照**：

| 要求 | 交付位置 |
|---|---|
| 复杂需求解析 / 动态调度 / 异常处理 | `orchestrator/requirement.py`、`workflow.py`（重试、备用模型、`AGENT_DEGRADED` 降级） |
| 多格式数据 + 本地数据接口 + 数据校验 | `orchestrator/data_client.py`、`tools/mock_enterprise_api.py`、`tests/test-data-tools.py` |
| 完整报告 + Markdown/PDF 导出 | `agents/writer/skills/md-to-pdf/md_export.py`、`outputs/` |
| Checker 准确性审核 + 自动修正 + 详细审核报告 | `agents/checker/skills/md-lint/md_fix.py`、`md_lint.py`、各运行目录 `checker-audit-report.md` |
| 系统集成（网关/自动加载/WebUI 边界） | `docs/deployment.md`（OpenClaw Gateway 计划任务、Dashboard） |
| 两个测试场景 | `tests/data/tech-q2/`、`tests/data/admin-q1/` 与 `tests/logs/scenarios/` |
| 演示视频 / 系统开发文档 | `docs/demo-script.md`（录屏分镜）、`docs/system-development.md` |

### 5.6 部署、架构分析与最终报告（实验五）

```powershell
# 稳定性浸泡测试（离线 mock，30 轮；也可 --minutes 30 跑满半小时）
python scripts/stability-test.py --iterations 30

# 把 docs/ 下的 Markdown 批量转换为 Word（输出到 docs/docx/）
python tools/md_to_docx.py
```

- 系统部署文档（含性能调优、30 分钟在线浸泡步骤、备份迁移）：[`docs/deployment.md`](docs/deployment.md) / `docs/docx/系统部署文档.docx`；
- 体系结构图：[`docs/architecture-diagram.svg`](docs/architecture-diagram.svg)（矢量）、[`architecture-diagram.png`](docs/architecture-diagram.png)（2x 高清）、[`architecture-diagram.md`](docs/architecture-diagram.md)（Mermaid 可编辑源）；
- 架构分析报告（约 4000 字，含与 JADE 等传统 MAS 的对比）：[`docs/architecture-analysis-report.md`](docs/architecture-analysis-report.md) / `docs/docx/架构分析报告.docx`；
- 最终实验报告（汇总模块 1–5）：[`docs/final-experiment-report.md`](docs/final-experiment-report.md) / `docs/docx/最终实验报告.docx`；
- 稳定性实测：30 轮浸泡 100% 通过（平均 1.77s/轮），报告见 `tests/logs/stability/`。

## 6. 测试结论

见 [`tests/test-cases.md`](tests/test-cases.md) 与 `tests/logs/` 下的真实运行日志。

## 7. 安全说明

- 本仓库不含 DeepSeek API Key、Gateway Token 等密钥；
- 完整 `openclaw.json` 仅保存在本机 `~/.openclaw/`，提交前必须脱敏；
- `node_modules/`、`dist/`、SQLite 会话数据库均已在 `.gitignore` 中排除。
