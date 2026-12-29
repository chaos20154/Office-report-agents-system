# 系统部署文档（实验五）

> 适用版本：OpenClaw `2026.10.10`（Node 版，npm 全局安装）+ Python 3.13 编排层。
> 本文档同时作为实验五交付物“系统部署文档”：**未使用 Docker**，第 1–6 节为完整部署步骤，第 7 节为性能调优，第 8 节为稳定性测试（含 30 分钟在线浸泡步骤），第 9 节为备份与卸载。
> 仓库：<https://github.com/chaos20154/Office-report-agents-system>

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

---

## 7. 性能调优

系统的耗时主要来自大模型 API 调用（一次端到端约 7 次交接），其次是浏览器导出 PDF。已采取与可进一步采取的调优措施如下。

### 7.1 已内置的优化

| 措施 | 位置 | 效果 |
| --- | --- | --- |
| 生成类步骤使用 `deepseek-flash` 并关闭 thinking | `orchestrator/__main__.py` 默认参数 `--model-override`、`--thinking off` | 单次调用从数十秒降到 5–15 秒，成本显著降低 |
| 数据内联进消息，Agent 不读文件、不调 exec | `workflow.py` 的 `data_bundle_md` 与工具约束提示词 | 消除 Agent 反复调用工具的开销（实验三曾出现 76 次工具调用后超时） |
| 篇幅与上下文上限 | `LENGTH_HINTS`、`MAX_PAYLOAD_CHARS=12000` | 防止长报告导致输入 token 膨胀与超时 |
| 瞬时错误重试 + 备用模型 | `openclaw_runner.py`、`workflow.py` 的 `MODEL_FALLBACK` | 限流/抖动时自动恢复，避免整轮重跑 |
| 本地数据接口 + 文件回退 | `data_client.py`、`mock_enterprise_api.py` | 接口不可用时不等待超时，直接读 CSV |
| PDF 独立浏览器配置目录 + 落盘轮询 | `md_export.py` | 避免与用户已打开的 Edge 争用默认 profile，导出稳定 |
| 浸泡测试成功轮次自动清理 | `scripts/stability-test.py` | 长时间压测不占满磁盘 |

### 7.2 演示前的进一步建议

1. **网络与余额**：确认 DeepSeek 余额充足、网络可直连 `api.deepseek.com`；演示前先完整跑通一次，避免现场首次冷启动。
2. **模型分级**：常规步骤用 flash；若审核质量不足，可用 `--fallback-model deepseek/deepseek-v4-pro` 在主模型失败时兜底，或单独把 checker 固定为 pro（成本更高、判断更稳）。
3. **并行化（后续优化）**：多个数据域的取数相互独立，可把 `DataProvider.load_all` 改为线程池并行；Planner 初稿与数据统计也可并行。
4. **缓存**：相同数据域的统计结果可按文件修改时间缓存，重复运行时跳过计算。
5. **PDF 导出**：优先使用本机 Edge/Chrome；无浏览器环境可先导出 HTML，或在 Linux 服务器安装 `chromium` 后使用同一脚本。
6. **Gateway 冷启动**：开机后计划任务自动启动，约 30 秒内 18789 端口可用；演示前先访问一次 Dashboard 预热。

---

## 8. 稳定性测试

### 8.1 离线浸泡测试（编排与工具层，无需 API 余额）

```powershell
# 30 轮固定迭代
python scripts/stability-test.py --iterations 30

# 连续跑满 30 分钟（时间模式）
python scripts/stability-test.py --minutes 30

# 技术部场景 + 保留每轮现场
python scripts/stability-test.py --iterations 100 --scenario tech-q2 --keep-runs
```

每轮独立运行完整工作流（需求解析→7 次交接→数据校验→md_fix/md_lint→产物落盘），输出：

- `tests/logs/stability/soak-report-<时间戳>.csv`：每轮耗时、结论、产物大小、错误；
- `tests/logs/stability/soak-summary.md`：成功率、平均/P95 耗时、失败明细。

**本机实测（2026-12-29）**：30 轮全部 PASS，成功率 100%，单轮平均 1.77s、P95 1.82s，审核结论均为 pass，无崩溃与产物缺失。

### 8.2 在线 30 分钟浸泡测试（模型 + Gateway 层，建议演示前执行）

离线浸泡不经过大模型。要验证 API 限流、Gateway 长时运行与浏览器进程残留，按以下步骤进行：

1. 确认 Gateway 与余额正常（`http://127.0.0.1:18789/` 可打开）；
2. 在仓库根目录循环运行两个场景，持续 30 分钟（PowerShell）：

```powershell
$end = (Get-Date).AddMinutes(30)
$i = 0
while ((Get-Date) -lt $end) {
    $i++
    python -m orchestrator --scenario admin-q1 --run-id "soak-online-admin-$i"
    if ($LASTEXITCODE -ne 0) { Write-Host "第 $i 轮失败，见 runs/soak-online-admin-$i" -ForegroundColor Red }
    python -m orchestrator --scenario tech-q2 --run-id "soak-online-tech-$i"
    if ($LASTEXITCODE -ne 0) { Write-Host "第 $i 轮失败，见 runs/soak-online-tech-$i" -ForegroundColor Red }
}
```

3. 观察项：
   - 每轮是否 `审核结论：pass`、PDF 是否生成；
   - `events.jsonl` 中是否出现 `MODEL_FALLBACK`、`AGENT_DEGRADED`、`WORKFLOW_ERROR`（偶发重试可接受，连续失败需排查余额/网络）；
   - 任务管理器中 `node.exe`、`msedge.exe` 内存与进程数是否持续增长（PDF 子进程应正常退出）；
   - 磁盘占用：`runs/` 每轮约数百 KB，长时间运行后可归档或清理（保留 `tests/logs/scenarios/` 与 `tests/logs/stability/` 即可）。
4. 测试结束后把汇总结果（成功轮次、失败轮次、耗时、异常事件统计）写入 `tests/logs/stability/online-soak-summary.md`，作为实验五稳定性证据。

> 说明：在线浸泡会消耗模型 token，建议在演示前用较短时间（如 10 分钟）验证；30 分钟完整测试可在课程要求的“连续运行 30 分钟”环节现场或提前完成。

---

## 9. 备份、迁移与卸载

### 9.1 备份

需要备份的内容：

- 代码与文档：整个 `office-report-agents/` 目录（已托管 GitHub，`git push` 即可）；
- Agent 配置：`C:\Users\<用户名>\.openclaw\openclaw.json`（**含密钥，离线加密备份，切勿提交 Git**）；
- Agent workspace：`C:\Users\<用户名>\.openclaw\agents\<id>\`（若未把 `AGENTS.md`/skills 纳入仓库，需单独备份；本仓库 `agents/` 已包含可恢复副本）；
- 运行证据：`tests/logs/` 与 `outputs/`。

### 9.2 迁移到新电脑

1. 安装 Node.js 26.x 与 Python 3.13，`npm install -g openclaw`；
2. `git clone https://github.com/chaos20154/Office-report-agents-system.git`；
3. 执行 `openclaw onboard` 配置模型，或从加密备份恢复 `openclaw.json`；
4. 按第 2.1 节注册 5 个 Agent 并复制 `agents/` 下的 workspace 文件；
5. `python -m pip install -r requirements.txt`；
6. `python tests/test-data-tools.py` 与 `.\scripts\run-scenario.ps1 -Scenario admin-q1` 验证。

### 9.3 卸载

```powershell
# 停止并删除 Gateway 计划任务（需管理员 PowerShell）
openclaw gateway uninstall
# 卸载 CLI
npm uninstall -g openclaw
# 可选：删除本机配置与会话（会删除 API Key 与历史会话，谨慎）
Remove-Item -Recurse -Force "$env:USERPROFILE\.openclaw"
```

