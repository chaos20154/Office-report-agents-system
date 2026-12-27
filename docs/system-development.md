# 系统开发文档：基于 OpenClaw 的多 AI Agent 智能办公协作系统（实验四）

> 适用版本：OpenClaw `2026.10.10`（Node 版，npm 全局安装）+ Python 3.13 标准库编排层。
> 仓库：<https://github.com/chaos20154/Office-report-agents-system>

---

## 1. 系统概述

本系统面向“企业办公汇报”场景：用户用一句自然语言提出需求（例如“生成 2026 年第二季度技术部工作汇报，包含项目进度、人员考勤、成果统计，导出 PDF”），系统由 **5 个分工明确的 AI Agent** 协作完成需求解析、大纲规划、数据取数与校验、报告撰写、格式与内容审核，最终交付 Markdown 报告与 PDF 文件，并留下完整的消息台账、工具调用日志和审核报告。

### 1.1 为什么是“OpenClaw + Python 编排器”，而不是指导书里的 `python openclaw/gateway.py`

实验指导书由 AI 生成，其中“`pip install openclaw`、`python openclaw/gateway.py`、`config.yaml`、`http://localhost:8000`”等描述对应的是一个**想象中的 Python 版 OpenClaw**，与真实发行版不符。真实 OpenClaw 是 Node.js 应用：

- 安装方式：`npm install -g openclaw`（要求 Node ≥ 24.16 或 ≥ 26.1）；
- Agent 注册：`~/.openclaw/openclaw.json` 的 `agents.entries`，每个 Agent 有独立 workspace 与 `AGENTS.md` 岗位说明书；
- 能力扩展：Agent workspace 下的 `skills/<skill>/SKILL.md` + 脚本；
- 调用方式：`openclaw agent --agent <id> --message-file <文件> --json`（单次非交互调用），或通过 Gateway（`127.0.0.1:18789`）与 WebUI 交互。

本系统的做法是：**Agent 的“人格、职责、协作协议”用 OpenClaw 原生机制定义（`AGENTS.md` + 配置 + Skill），而“固定协作流程、消息审计、工具执行、异常降级”由一个独立的 Python 编排器实现**。这样既真正运行在 OpenClaw 之上（每个环节都是真实的 `openclaw agent` 调用，模型为 DeepSeek），又能保证实验要求的“完整协作日志、时序图、调试报告、可复现测试”。

> 边界说明：OpenClaw 原生的 `agents team` / `sessions_spawn` / A2A 通道适合“模型自主路由”的开放协作，但难以保证固定的七步流程、逐消息审计和“驳回—修订”闭环。课程实验要求可复现与可审计，因此采用“文件型消息总线 + 确定性工作流编排器”，底层仍逐跳调用 OpenClaw CLI。这是工程上的有意选择，不是未完成。

---

## 2. 总体架构

```mermaid
flowchart TB
    U[用户自然语言需求] --> CLI[python -m orchestrator<br/>入口/需求解析]
    CLI --> REQ[requirement.py<br/>RequirementSpec 结构化需求]
    CLI --> API[mock_enterprise_api.py<br/>本地企业数据接口 :8765]
    CLI --> WF[workflow.py<br/>确定性工作流状态机]

    subgraph 编排层 Python
      WF --> BUS[bus.py 文件型消息总线<br/>messages.jsonl / events.jsonl / inbox/outbox]
      WF --> DC[data_client.py<br/>多格式读取·校验·统计·HTTP客户端]
      WF --> RUN[openclaw_runner.py<br/>subprocess 调 openclaw agent CLI<br/>重试/备用模型/超时]
      WF --> TOOLS[工具运行时<br/>md_fix / md_lint / md_export]
      DC --> API
      DC --> CSV[(tests/data/**.csv<br/>txt/docx 本地文件)]
    end

    RUN --> OC[OpenClaw Gateway :18789]
    OC --> M1[manager]
    OC --> M2[planner]
    OC --> M3[data-agent]
    OC --> M4[writer]
    OC --> M5[checker]
    OC --> LLM[(DeepSeek API)]

    WF --> OUT[outputs/场景/*.md, *.pdf<br/>checker-audit-report.md]
    BUS --> LOG[runs/run-id/<br/>协作日志/消息台账/原始响应]
```

分层说明：

| 层 | 组成 | 职责 |
| --- | --- | --- |
| 接入层 | `orchestrator/__main__.py`、WebUI（OpenClaw Dashboard） | 接收需求、解析参数、自动拉起数据接口、触发流程 |
| 编排层 | `requirement.py`、`workflow.py`、`bus.py`、`openclaw_runner.py` | 需求结构化、流程调度、消息投递、重试与降级、产物归档 |
| 数据层 | `data_client.py`、`tools/mock_enterprise_api.py`、`tests/data/` | CSV/TXT/DOCX 读取、数据校验、统计指标、HTTP 数据接口、本地回退 |
| Agent 层 | `agents/<id>/AGENTS.md` + OpenClaw 注册配置 | 5 个岗位的职责、输出约束、通信协议 |
| 工具层 | `agents/*/skills/`（csv-summary、md-to-pdf、md-lint） | 统计、HTML/PDF 导出、格式检查与自动修正 |
| 模型层 | DeepSeek（`deepseek-flash` 主用，`deepseek-v4-pro` 备用） | 理解、规划、撰写、审核等语义任务 |

---

## 3. 目录结构（仅列实验四相关）

```
office-report-agents/
├── orchestrator/                  # 多 Agent 编排层（Python，标准库为主）
│   ├── __main__.py                # 命令行入口：--scenario/--task/--no-api 等
│   ├── requirement.py             # 自然语言需求解析 → RequirementSpec
│   ├── workflow.py                # 七步工作流 + 修订循环 + 工具调用 + 降级
│   ├── bus.py                     # 文件型消息总线（信封/台账/inbox/outbox）
│   ├── openclaw_runner.py         # openclaw agent CLI 封装（重试/备用模型）
│   ├── data_client.py             # 多格式读取、校验、统计、HTTP 客户端、Provider
│   └── report.py                  # 协作日志 Markdown/CSV 渲染
├── tools/
│   ├── mock_enterprise_api.py      # 模拟企业数据 HTTP 接口（纯标准库）
│   └── make_sample_docx.py        # 生成 DOCX 表格样例
├── agents/
│   ├── manager/AGENTS.md
│   ├── planner/AGENTS.md
│   ├── data-agent/AGENTS.md
│   ├── writer/AGENTS.md
│   │   └── skills/md-to-pdf/md_export.py   # Markdown→HTML→PDF
│   └── checker/AGENTS.md
│       └── skills/md-lint/
│           ├── md_lint.py         # 格式规则检查
│           └── md_fix.py          # 格式自动修正（实验四新增）
├── tests/
│   ├── data/
│   │   ├── tech-q2/               # 场景一：projects/attendance/achievements.csv
│   │   ├── admin-q1/satisfaction.csv  # 场景二：行政满意度
│   │   └── formats/               # docx/txt/脏数据样例
│   ├── test-data-tools.py         # 数据层 20 项自测
│   └── logs/scenarios/            # 两个场景的归档运行结果
├── outputs/<scenario>/           # 最终 Markdown + PDF（演示交付物）
├── config/openclaw.agents.json    # 脱敏后的 Agent 注册配置片段
└── docs/                          # 通信协议、时序图、调试报告、本开发文档等
```

---

## 4. 五个 Agent 的职责与实现方式

| Agent | OpenClaw id | 岗位说明书 | 核心职责（实验四） |
| --- | --- | --- | --- |
| 项目经理 | `manager` | `agents/manager/AGENTS.md` | 解析并确认需求、分派任务、异常时兜底汇总、最终交付说明 |
| 规划师 | `planner` | `agents/planner/AGENTS.md` | 按需求数据域设计大纲；数据回传后定稿大纲，数据不足处显式标注 |
| 数据工程师 | `data-agent` | `agents/data-agent/AGENTS.md` | 多格式数据整理、校验结果解读、统计指标输出（工具由编排器执行，结果内联） |
| 撰稿人 | `writer` | `agents/writer/AGENTS.md` | 按大纲写完整规范报告；修订轮按审核意见改稿；导出 Markdown/PDF |
| 审核员 | `checker` | `agents/checker/AGENTS.md` | 完整性/数据准确性/格式/可读性四维审核；机器检查结果 + LLM 语义审核合并成详细报告 |

**“开发 Agent”在本项目中的三层含义**：

1. **行为层**：`AGENTS.md` 定义角色、输入输出、约束、通信协议（对应“人格与职责”）；
2. **配置层**：`openclaw.json` 的 `agents.entries` 注册 id、workspace、模型；脱敏片段见 `config/openclaw.agents.json`；
3. **能力层**：`skills/` 下的脚本与 `orchestrator/` 工具运行时，让 Agent 能真正读数据、校验、导出文件。

只有 Markdown 说明书的 Agent 只能“说话”；本系统的动手能力来自第 3 层。

---

## 5. 核心代码逻辑

### 5.1 需求解析 `orchestrator/requirement.py`

把一句自然语言解析成结构化规格 `RequirementSpec`：

- `department`：技术部/行政部/财务部/市场部/人力资源部等关键词；
- `period / year / quarter`：正则识别“2026 年第二季度 / 2026Q2 / Q1”等；
- `domains`：按关键词识别 `projects / attendance / achievements / satisfaction` 四个数据域；
- `output_format / export_pdf`：识别“PDF/导出/打印”；
- `focus`：识别“重点突出满意度”等强调项；
- `scenario_hint`：规则映射到内置数据场景（技术部 Q2→`tech-q2`，行政部 Q1→`admin-q1`）。

解析结果同时以 Markdown 表格打印并写入 `events.jsonl`（`REQUIREMENT_PARSED`），作为“复杂需求解析”的可审计证据。规则解析不依赖大模型，**确定、可测试、零成本**；语义歧义部分仍由 Manager Agent 在流程中确认。

### 5.2 数据层 `orchestrator/data_client.py`

**多格式读取 `read_tabular(path)`**：

- `.csv/.txt`：用 `csv` 模块，自动探测逗号/制表符/竖线分隔，`utf-8-sig` 兼容带 BOM 的 Excel 导出；
- `.docx`：把 docx 当 zip 打开，解析 `word/document.xml`，用正则提取 `<w:tr>` 行、`<w:tc>` 单元格、`<w:t>` 文本。注意标签正则必须写成 `<w:t(?:\s[^>]*)?>`，否则会误匹配 `<w:tcW>`（开发中实际踩过并修复，见 `docs/debug-report.md` 实验四补充）。

**数据校验 `validate_dataset(domain, headers, rows)`** 返回问题列表，每条含 `level(error/warning) / row / field / message`：

- 缺失值 → warning；主键重复 → error；
- 数值范围：完成度 0–100、满意度 0–5、评分非负、请假 ≤ 出勤 → error；
- 枚举：项目状态限定为 `未开始/进行中/已完成/已延期/已取消`，非法值 → warning；
- 业务规则：请假天数大于出勤天数 → error。

**统计汇总 `summarize(domain, headers, rows)`**：

- `projects`：各状态计数、平均完成度；
- `attendance`：平均出勤、加班合计、请假合计；
- `achievements`：成果总数与类型/人员分布；
- `satisfaction`：平均评分、评价总数、投诉总数、按评分降序的服务排名。

**HTTP 数据接口与回退 `EnterpriseAPIClient` / `DataProvider`**：

- `tools/mock_enterprise_api.py` 用标准库 `ThreadingHTTPServer` 提供 `/api/health`、`/api/domains`、`/api/<domain>`，把数据目录下的同名 CSV 以 JSON 返回，模拟企业内部数据服务；
- `DataProvider.load_domain()` 先请求 HTTP 接口，失败（未启动/超时/非 200）自动回退本地 CSV，并在事件流记录 `TOOL_CALL / TOOL_RESULT / VALIDATION_DONE`，体现“本地数据接口 + 容错”。

### 5.3 消息总线 `orchestrator/bus.py`

每条 Agent 消息是一个 `Message` 信封：

```json
{
  "msg_id": "M-006", "run_id": "exp4-real-tech-01", "timestamp": "2026-12-27T21:32:36+08:00",
  "sender": "writer", "receiver": "checker", "msg_type": "DRAFT_HANDOFF",
  "subject": "初稿提交审核（含机器检查结果）", "correlation_id": "exp4-real-tech-01",
  "payload": "……Markdown 正文……", "in_reply_to": "M-005", "status": "replied"
}
```

持久化与投递：

- `messages.jsonl`：全量消息台账（可回放）；
- `events.jsonl`：流程事件（发送/接收/Agent 启停/模型切换/降级/修订/PDF 导出）；
- `inbox/<agent>/M-xxx.json`、`outbox/<agent>/M-xxx-reply.md`：模拟邮箱；
- `prompts/`、`raw/`：每次调用的完整提示词与模型原始响应，便于复现与排错。

### 5.4 OpenClaw 调用封装 `orchestrator/openclaw_runner.py`

`run_agent(agent_id, message_file, session_key, ...)` 通过 `subprocess` 执行：

```
openclaw agent --agent <id> --message-file <prompt.txt> --json \
  --session-key <run-step-msg> --timeout 300 --model deepseek/deepseek-flash --thinking off
```

- 从 `result.payloads[0].text` 取正文，从 `result.meta.agentMeta.model`、`result.meta.durationMs` 取元信息；
- 网络/限流等瞬时错误自动重试 1 次（指数退避）；
- 失败时抛出 `AgentRunError`，由工作流决定是否切换备用模型或降级。

### 5.5 工作流状态机 `orchestrator/workflow.py`

一次运行的主链路（7 次交接，驳回时最多 1 轮修订）：

```
user → manager(需求确认/分派)
     → planner(初稿大纲)
     → data-agent(工具取数+校验+统计)
     → planner(定稿大纲)
     → writer(完整报告初稿)
     → [md_fix 自动修正] → [md_lint 机器检查]
     → checker(语义审核)
           ├─ 通过 → manager(汇总) → PDF 导出
           └─ 需修改/无法判定 → writer(修订) → 重新机器检查 → checker(复审) → manager
```

关键设计：

1. **数据内联**：DataAgent 不直接访问文件系统，工具结果（统计 Markdown + 校验问题）由编排器内联进消息，避免 Agent 滥用 `exec/read` 工具导致超时（实验三 run01 的真实教训）；
2. **篇幅约束**：每一步有 `LENGTH_HINTS` 字数上限，payload 超 12000 字截断，防止长上下文导致超时；
3. **结论解析**：`parse_verdict()` 只认真正的“审核结果：通过/需修改”行，并先剔除“无需修改”中的“需修改”子串，避免误判驳回；
4. **异常处理与动态调度**：
   - 瞬时错误：runner 内重试；
   - 主模型失败：`MODEL_FALLBACK` 事件后切换 `--fallback-model`（默认 `deepseek-v4-pro`）重试；
   - 仍失败：若该步提供 `fallback_text`（如 DataAgent 直接用工具统计结果、Manager 用默认计划），记录 `AGENT_DEGRADED` 并继续，保证流程与日志完整；
   - Checker 复审失败不阻断，保留初审意见进入汇总；
5. **审核闭环**：`md_fix` → `md_lint` → LLM 审核，机器日志与语义意见合并写入 `checker-audit-report.md`；
6. **产物管理**：最终稿写入 `outputs/<scenario>/`，同时在 `runs/<run-id>/` 保留 `writer-draft.md`、`final-report.md`、`summary.json`。

### 5.6 工具调用方法

**（1）数据层自测（不需要大模型）**

```powershell
python tests/test-data-tools.py
```

**（2）启动模拟企业数据接口**

```powershell
python tools/mock_enterprise_api.py --data-dir tests/data/tech-q2 --port 8765
# 健康检查：http://127.0.0.1:8765/api/health
# 数据：  http://127.0.0.1:8765/api/projects
```

编排器在真实运行时会自动拉起该服务，结束自动关闭；`--no-api` 可跳过 HTTP 直接读文件。

**（3）Markdown 导出 HTML/PDF**

```powershell
python agents/writer/skills/md-to-pdf/md_export.py report.md          # HTML
python agents/writer/skills/md-to-pdf/md_export.py report.md --pdf   # HTML + A4 PDF
```

**（4）格式检查与自动修正**

```powershell
python agents/checker/skills/md-lint/md_lint.py report.md            # 仅检查，退出码 0/1
python agents/checker/skills/md-lint/md_fix.py report.md             # 原地自动修正
python agents/checker/skills/md-lint/md_fix.py report.md --check     # 只检查不修改
```

**（5）单 Agent 手动对话（调试用）**

```powershell
openclaw agent --agent checker --message-file prompt.txt --json --session-key debug-01 --timeout 300
```

---

## 6. 端到端运行方法

```powershell
# 0) 本机 Node 若不在 PATH（实验机为 D:\develop\node.js）
$env:Path = "D:\develop\node.js;" + $env:Path

# 1) 数据层 20 项自测
python tests/test-data-tools.py

# 2) 离线演练（不调用大模型，验证编排/工具/PDF 全链路）
python -m orchestrator --mock --scenario tech-q2
python -m orchestrator --mock --scenario admin-q1

# 3) 真实运行两个测试场景
python -m orchestrator --scenario tech-q2
python -m orchestrator --scenario admin-q1

# 4) 自定义自然语言需求
python -m orchestrator --task "生成2026年第一季度行政部工作汇报，重点突出行政服务满意度，格式为Markdown"
```

运行产物：

- `outputs/tech-q2/*.md / *.pdf`、`outputs/admin-q1/*.md`：最终交付物；
- `runs/<run-id>/collaboration-log.md|.csv`：完整协作日志；
- `runs/<run-id>/messages.jsonl`、`events.jsonl`：消息与事件台账；
- `runs/<run-id>/checker-audit-report.md`：详细审核报告；
- `runs/<run-id>/prompts/`、`raw/`：提示词与模型原始响应。

---

## 7. 与实验四考核要求对照表

| 指导书要求（5.4） | 实现位置 |
| --- | --- |
| Manager 复杂需求解析、动态调度、异常处理（Agent 未响应重新分配） | `requirement.py` + `workflow.py` 的 `handoff/模型切换/降级`；`MODEL_FALLBACK`、`AGENT_DEGRADED` 事件 |
| Planner 详细大纲、按需求调整结构 | `planner` 两次交接（初稿/定稿），数据域由 `RequirementSpec.domains` 动态决定 |
| DataAgent 支持 txt/csv/docx、本地数据接口、数据校验 | `data_client.py`、`mock_enterprise_api.py`、`validate_dataset` |
| Writer 完整规范报告、Markdown、导出 Markdown/PDF | `writer` + `md_export.py --pdf`（Edge headless） |
| Checker 准确性审核、格式规范、简单自动修正、详细审核报告 | `md_fix.py` + `md_lint.py` + LLM 四维审核 + `checker-audit-report.md` |
| 系统集成：统一网关、启动自动加载、WebUI 触发 | OpenClaw Gateway（计划任务 `OpenClaw Gateway` 开机自启）+ `openclaw.json` 自动注册 5 Agent；WebUI 可单 Agent 对话，批量流程由 CLI/编排器触发（边界见 1.1） |
| 测试场景 1：技术部 Q2（进度+考勤+成果，Markdown+PDF） | `tests/data/tech-q2/`、`outputs/tech-q2/`、归档 `tests/logs/scenarios/` |
| 测试场景 2：行政部 Q1（突出满意度，Markdown） | `tests/data/admin-q1/`、`outputs/admin-q1/`、归档 `tests/logs/scenarios/` |
| 交付：完整代码、演示视频、系统开发文档 | 本仓库；`docs/demo-script.md` 为录屏分镜（视频需本机录屏）；本文档 |

---

## 8. 已知限制与后续优化

1. WebUI 目前适合与单个 Agent 对话；“一句话触发完整多 Agent 流程”由编排器 CLI 承担。后续可把编排器封装为 OpenClaw Skill 或 Webhook 插件，实现 Dashboard 按钮触发。
2. 模拟企业接口是只读 CSV 服务；接入真实企业系统时，只需把 `EnterpriseAPIClient` 的 `fetch_domain` 替换为真实 REST/数据库驱动，数据校验与统计逻辑可复用。
3. 修订循环当前上限 1 轮（防止无限修改与成本失控）；可按 `summary.json` 的 `verdict` 与审核意见扩展为多轮。
4. PDF 依赖本机 Edge/Chrome；无浏览器环境可先导出 HTML，或在实验五的 Docker 镜像中安装 Chromium。
