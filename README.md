# 基于 OpenClaw 的多 AI Agent 智能办公协作系统

软件体系结构研究生实验（实验二：单 Agent 开发）交付仓库。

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

> 说明：Manager 到其余 Agent 的自动派发（subagents 路由）属于实验三“多 Agent 协作”内容；实验二阶段各 Agent 独立测试，Writer 的上游输入由测试用例手动提供。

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
└── docs/screenshots/        # 配置截图、UI 对话截图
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

## 6. 测试结论

见 [`tests/test-cases.md`](tests/test-cases.md) 与 `tests/logs/` 下的真实运行日志。

## 7. 安全说明

- 本仓库不含 DeepSeek API Key、Gateway Token 等密钥；
- 完整 `openclaw.json` 仅保存在本机 `~/.openclaw/`，提交前必须脱敏；
- `node_modules/`、`dist/`、SQLite 会话数据库均已在 `.gitignore` 中排除。
