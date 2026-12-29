# 系统体系结构图

## 1. 矢量图（SVG，可直接插入 Word / 浏览器打开导出 PNG）

![系统体系结构图](architecture-diagram.svg)

> 源文件：[`architecture-diagram.svg`](architecture-diagram.svg)。可用浏览器打开后“另存为 PNG/PDF”，或用 draw.io / Visio 导入 SVG 后二次编辑。

## 2. Mermaid 可编辑源（GitHub 直接渲染）

```mermaid
flowchart TB
    U1["用户浏览器 WebUI<br/>Dashboard :18789（单 Agent 对话）"]
    U2["命令行 / 一键脚本<br/>python -m orchestrator"]

    subgraph ORCH["编排层（Python 标准库 · 确定性工作流）"]
        REQ["requirement.py<br/>需求解析 RequirementSpec"]
        WF["workflow.py<br/>7 步状态机 · 修订循环 · 重试/降级"]
        BUS["bus.py 消息总线<br/>messages/events.jsonl · inbox/outbox"]
        RUN["openclaw_runner.py<br/>CLI 封装 · 瞬时重试 · 备用模型"]
    end

    subgraph OC["OpenClaw 运行时（Node v26 · Gateway :18789 · 计划任务自启）"]
        GW["OpenClaw Gateway<br/>统一入口 / Token 认证 / 会话管理 / agents.entries 自动加载"]
        M["manager 项目经理"]
        P["planner 规划师"]
        D["data-agent 数据工程师"]
        W["writer 撰稿人"]
        C["checker 审核员"]
        GW --> M & P & D & W & C
    end

    LLM[("DeepSeek 在线大模型<br/>flash 主用 / v4-pro 备用")]

    subgraph TOOL["工具、数据与产物层"]
        SK["Skills 技能脚本<br/>csv-summary · md_export(PDF) · md_lint · md_fix"]
        DC["数据层<br/>data_client.py（CSV/TXT/DOCX·校验·统计）<br/>mock_enterprise_api.py（HTTP :8765）"]
        OUT["产物与审计<br/>outputs/*.md,*.pdf<br/>runs/&lt;id&gt;/ 台账 · checker-audit-report.md"]
    end

    U1 -. 单 Agent 对话 .-> GW
    U2 --> WF
    WF --> REQ
    WF --> BUS
    WF --> RUN
    RUN -->|"openclaw agent CLI（每步一次）"| GW
    GW <-->|"模型推理 HTTPS"| LLM
    WF -. 工具运行时调用 .-> SK
    WF -. 工具运行时调用 .-> DC
    DC --> OUT
    WF --> OUT
```

## 3. 交互关系说明

1. **入口有两个**：WebUI 面向“人与单个 Agent”的直接对话；CLI/一键脚本面向“一句话触发完整多 Agent 流程”，由编排器驱动。
2. **编排器与 OpenClaw 的关系**：编排器不替代 OpenClaw，而是通过 `openclaw agent` CLI 逐跳调用 Gateway 后的 5 个 Agent；Agent 的注册、人格与技能仍由 OpenClaw 管理。
3. **消息与状态**：Agent 之间不共享内存，所有上下文经 `bus.py` 以消息信封显式传递，并持久化为 JSONL 台账与 inbox/outbox 目录。
4. **工具执行位置**：数据读取、格式修正、PDF 导出等确定性工具由编排器的“工具运行时”执行，结果内联进下一条消息；Agent 专注语义任务，避免工具滥用导致超时（实验三真实故障的修复决策）。
5. **数据接口**：`mock_enterprise_api.py` 模拟企业 HTTP 数据服务，`data_client.py` 优先访问接口、失败回退本地文件；接入真实 OA/考勤系统时只需替换 HTTP 客户端实现。
6. **模型层**：主用 `deepseek-flash`（快、成本低），故障时切换 `deepseek-v4-pro`；API Key 仅保存在本机 `openclaw.json`，不进入版本库。
