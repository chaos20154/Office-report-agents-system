# 部署与运行说明（实验四）

本文档面向**在一台新电脑上复现本系统**的同学，按顺序执行即可。本机实测环境：Windows 11、Node.js `v26.13.0`、npm `11.20.0`、Python `3.13.16`、OpenClaw `2026.10.10`、Microsoft Edge。

---

## 1. 环境准备

| 软件 | 版本要求 | 检查命令 |
| --- | --- | --- |
| Node.js | ≥ 24.16 且 <25，或 ≥ 26.1（OpenClaw 硬性要求） | `node -v` |
| npm | 随 Node 安装（实测 11.x） | `npm -v` |
| Python | 3.10+（实测 3.13） | `python --version` |
| 浏览器 | Edge 或 Chrome（仅 PDF 导出需要） | 系统自带即可 |

> 若 `node -v` 显示 v22.x，说明 PATH 中是其他软件自带的旧 Node（例如沙箱内置 Node）。请安装新版 Node 后，在当前 PowerShell 会话临时前置其目录：
> `$env:Path = "D:\develop\node.js;" + $env:Path`（路径按实际安装位置修改）。

Python 依赖（仅 PDF 的表格渲染需要 `markdown`；其余全部使用标准库）：

```powershell
python -m pip install markdown
```

---

## 2. 安装并初始化 OpenClaw

```powershell
npm install -g openclaw
openclaw --version
```

首次使用配置模型（DeepSeek 为例，也可使用 OpenAI 兼容的其他服务商）：

```powershell
openclaw onboard
```

按提示选择模型提供商并填入 API Key。配置写入 `C:\Users\<用户名>\.openclaw\openclaw.json`。

> **密钥安全**：`openclaw.json` 含 API Key 与 Gateway token，**严禁提交到 GitHub**。仓库只提供脱敏片段 `config/openclaw.agents.json`，并已在 `.gitignore` 中排除 `openclaw.json`、`.env`。

### 2.1 注册 5 个 Agent

OpenClaw 的 Agent 由两部分组成：

1. `openclaw.json` 的 `agents.entries` 中注册 `manager / planner / data-agent / writer / checker`，指定 workspace 与模型；
2. 每个 workspace 下放 `AGENTS.md`（岗位说明书）与 `skills/`（技能脚本）。

仓库中的 `agents/` 目录就是 5 个 Agent 的 workspace 内容。注册方式二选一：

- **方式 A（推荐，图形界面）**：`openclaw` 启动后在 Dashboard 的 Agents 页面新建 5 个自定义 Agent，id 与上表一致，然后把仓库 `agents/<id>/` 下的 `AGENTS.md`、`skills/` 复制到对应 workspace（`C:\Users\<用户名>\.openclaw\agents\<id>\workspace\`）；
- **方式 B（配置文件）**：参考 `config/openclaw.agents.json` 片段，把 5 个 entry 合并进 `~/.openclaw/openclaw.json` 的 `agents.entries`，再复制 workspace 文件。

注册后验证（每个 Agent 一次简单对话）：

```powershell
openclaw agent --agent manager --message "你好，用一句话说明你的职责" --json
```

返回 JSON 中 `result.payloads[0].text` 为回复正文即成功。

---

## 3. Gateway 与 WebUI（统一入口）

OpenClaw Gateway 提供本地 HTTP 服务与 Web Dashboard：

- 地址：`http://127.0.0.1:18789/`
- 认证：`openclaw.json` 中 `gateway.auth.token`（Dashboard 首次打开需输入）；
- 本机已把 Gateway 注册为 Windows 计划任务 `OpenClaw Gateway`（开机自启、崩溃后由计划任务拉起）。

安装/修复计划任务（**需管理员 PowerShell**）：

```powershell
openclaw gateway install
```

常用操作：

```powershell
openclaw gateway status          # 查看状态（若撞 fs-safe EACCES 见第 6 节，不影响实际服务）
# 若端口不通：结束占用 18789 的进程后重新启动计划任务
Get-NetTCPConnection -LocalPort 18789 -State Listen | Select-Object OwningProcess
Stop-Process -Id <PID> -Force
Start-ScheduledTask -TaskName "OpenClaw Gateway"
# 冷启动约 30 秒，然后访问 http://127.0.0.1:18789/
```

**WebUI 的使用边界（如实说明）**：Dashboard 可以与任意单个 Agent 对话、查看会话与工具调用；但“一句话触发固定七步多 Agent 流程并产出审计日志/PDF”由本仓库的编排器（CLI）承担，这是为了流程可复现、消息可审计。后续可把编排器封装为 OpenClaw Skill 或 Webhook 插件，实现在 Dashboard 内一键触发（见 `docs/system-development.md` 第 8 节）。

---

## 4. 数据接口（模拟企业数据服务）

编排器在真实运行时会**自动**拉起本地 HTTP 数据接口（默认 `127.0.0.1:8765`），结束自动关闭。也可手动启动用于演示：

```powershell
python tools/mock_enterprise_api.py --data-dir tests/data/tech-q2 --port 8765
# 浏览器访问：
#   http://127.0.0.1:8765/api/health
#   http://127.0.0.1:8765/api/projects
#   http://127.0.0.1:8765/api/attendance
```

接口把数据目录下的同名 CSV 以 JSON 返回；编排器优先走 HTTP，接口不可用时自动回退读取本地 CSV，不影响流程。

---

## 5. 一键运行

仓库根目录提供 `scripts/run-scenario.ps1`：

```powershell
# 场景一：技术部 2026 Q2（Markdown + PDF）
.\scripts\run-scenario.ps1 -Scenario tech-q2

# 场景二：行政部 2026 Q1（满意度重点，Markdown）
.\scripts\run-scenario.ps1 -Scenario admin-q1

# 离线演练（不调用大模型，验证链路与 PDF）
.\scripts\run-scenario.ps1 -Scenario tech-q2 -Mock
```

等价的原生命令：

```powershell
python tests/test-data-tools.py                 # 数据层 20 项自测
python -m orchestrator --scenario tech-q2       # 真实运行
python -m orchestrator --scenario admin-q1
python -m orchestrator --mock --scenario tech-q2
```

产物位置：

- 最终报告：`outputs/<scenario>/`（`.md`，技术部场景额外有 `.pdf`）；
- 运行台账：`runs/<run-id>/`（`collaboration-log.md/.csv`、`messages.jsonl`、`events.jsonl`、`checker-audit-report.md`、`summary.json`、`prompts/`、`raw/`）；
- 已归档的演示运行：`tests/logs/scenarios/tech-q2/`、`tests/logs/scenarios/admin-q1/`。

---

## 6. 常见问题

1. **`openclaw` 命令找不到 / Node 版本报错**：确认 Node ≥ 24.16 或 ≥ 26.1；在当前会话前置新版 Node 目录。
2. **`gateway status` 报 `filesystem did not enforce the private directory DACL ... EACCES`**：这是 OpenClaw 新版 `@openclaw/fs-safe` 在部分 Windows 环境（受控文件夹访问/杀软）下的目录 ACL 兼容问题。实测 Gateway、Dashboard、`openclaw agent` CLI 与插件均正常，可忽略该状态命令；若要消除，可按提示对 `%LOCALAPPDATA%\openclaw` 与 `~/.openclaw` 重置 ACL（`icacls <dir> /reset /T`），或设置 `XDG_CACHE_HOME` 到可写目录。
3. **`insufficient_balance_error`**：模型 API 余额不足，充值后重跑即可；编排器的重试/备用模型只处理瞬时错误与模型故障，不处理余额。
4. **18789 拒连（ECONNREFUSED）**：Gateway 未运行或正在冷启动；按第 3 节重启计划任务并等待约 30 秒。
5. **PDF 没有生成**：确认已安装 `markdown` 库（表格渲染）；编排器已为 Edge/Chrome 指定独立 `--user-data-dir`，避免浏览器已打开时打印委托失败。也可先用 `md_export.py report.md` 生成 HTML，再用浏览器 Ctrl+P 另存 PDF。
6. **PowerShell 执行策略阻止脚本**：`Set-ExecutionPolicy -Scope Process Bypass` 后再运行 `.ps1`。
7. **CSV 首列读不出来**：历史上 Excel 另存的 UTF-8 BOM 会导致首列表头带 `\ufeff`；数据层统一使用 `utf-8-sig` 读取，新数据请保存为“CSV UTF-8”。
