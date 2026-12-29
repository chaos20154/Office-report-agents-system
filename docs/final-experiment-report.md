# 多 AI Agent 智能办公协作系统 —— 最终实验报告

> 课程：软件体系结构（研究生）
> 实验名称：基于 OpenClaw 的多 AI Agent 智能办公协作系统开发
> 仓库：<https://github.com/chaos20154/Office-report-agents-system>
> 提交记录：`39e003c`（实验二）、`75d5d8b`（实验三）、`b5c3b3d`（实验四）、`a18b6d8`（进度面板/稳定性）
> 报告日期：2026-12-29

---

## 一、实验目的与完成情况

本实验要求基于 OpenClaw 完成一个多 AI Agent 智能办公协作系统，覆盖环境部署、单 Agent 开发、多 Agent 通信协作、完整业务系统开发、部署与架构分析五个模块。系统以“办公汇报自动生成”为业务场景，实现了从一句自然语言需求到 Markdown/PDF 报告交付的完整链路，并保留了可审计的消息台账、工具日志与审核报告。

| 模块 | 要求要点 | 完成情况 |
| --- | --- | --- |
| 模块 1 环境部署（15 分） | OpenClaw 安装、模型配置、HelloAgent、分工 | 已完成。Node v26.13 + OpenClaw 2026.10.10 + DeepSeek API；Gateway 计划任务自启；5 个 Agent 注册 |
| 模块 2 单 Agent 开发（20 分） | 5 个 Agent 代码、运行日志、测试报告 | 已完成。5 份 `AGENTS.md`、3 个 Python Skill、6 项脚本用例与 5 份真实 Agent 对话日志全部 PASS |
| 模块 3 多 Agent 协作（25 分） | 通信代码、协作日志、时序图、调试报告 | 已完成。文件型消息总线 + 确定性工作流编排器；真实运行 7 次交接；含驳回修订循环样例、Mermaid 时序图与调试报告 |
| 模块 4 系统开发（20 分） | 专业能力、系统集成、两个测试场景、演示与文档 | 已完成。需求解析、多格式数据、HTTP 数据接口、校验统计、PDF 导出、自动修正与详细审核报告；技术部 Q2（含 PDF）与行政部 Q1 两场景真实跑通 |
| 模块 5 部署与答辩（20 分） | 部署文档、体系结构图、架构分析报告、最终报告、PPT | 部署文档、体系结构图（SVG+Mermaid）、≥2000 字架构分析报告、本最终报告已完成；答辩 PPT 按本人安排暂不制作 |

## 二、实验环境

- 操作系统：Windows 11（PowerShell 7.6.4）；
- 运行时：Node.js `v26.13.0`、npm `11.20.0`、Python `3.13.16`；
- 框架：OpenClaw `2026.10.10`（npm 全局安装，Gateway 监听 `127.0.0.1:18789`）；
- 模型：DeepSeek 在线 API（`deepseek-flash` 主用，`deepseek-v4-pro` 备用，OpenAI 兼容协议）；
- 浏览器：Microsoft Edge（headless 导出 A4 PDF）；
- 版本管理：Git + GitHub 私有/公开仓库（凭据由 Git Credential Manager 缓存）。

> 说明：指导书由 AI 生成，其中 `pip install openclaw`、`python openclaw/gateway.py`、`config.yaml`、8000 端口、`github.com/openclaw-team/openclaw` 等描述与真实发行版不符。真实 OpenClaw 是 Node.js 应用，Agent 通过 `openclaw.json` 的 `agents.entries` 注册，能力通过 `AGENTS.md` 与 `skills/` 扩展。本实验以真实框架为准，并在 `docs/system-development.md` 与 `docs/deployment.md` 中记录了差异。

## 三、模块一：环境部署与验证

1. 安装 Node.js 26.x 与 OpenClaw：`npm install -g openclaw`；
2. 通过 `openclaw onboard` 配置 DeepSeek API Key（密钥仅存本机 `~/.openclaw/openclaw.json`，不提交仓库）；
3. 安装并修复 Gateway：早期 Windows 计划任务指向已丢失的 `gateway.cmd`，导致 Dashboard 报 `ECONNREFUSED 127.0.0.1:18789`；以管理员身份删除旧任务并执行 `openclaw gateway install` 后恢复，计划任务 `OpenClaw Gateway` 实现开机自启；
4. 使用 OpenClaw UI 的“新建智能体”完成 HelloAgent 验证。过程中发现 UI 新建流程会跳转到聊天界面且主 Agent 误把“创建智能体”理解为状态汇报，最终改为直接编写 `AGENTS.md` 并在 `openclaw.json` 注册，方式更可控、可版本化；
5. 已知非阻断问题：`openclaw doctor/gateway status` 在本机触发 `@openclaw/fs-safe` 私有目录 DACL 的 `EACCES`（受控文件夹访问/杀软兼容问题）。经实测 Gateway、Dashboard、`openclaw agent` CLI 与插件均正常，判定不影响实验，处理方式写入部署文档 FAQ。

## 四、模块二：单 Agent 开发

### 4.1 Agent 设计

系统定义五个岗位：

| Agent | 职责 |
| --- | --- |
| manager | 需求确认、任务分派、异常兜底、最终汇总 |
| planner | 大纲设计、按数据域调整结构、数据回传后定稿 |
| data-agent | CSV/TXT/DOCX 读取、数据校验、统计指标整理 |
| writer | 完整 Markdown 报告撰写、按审核意见修订、PDF 导出 |
| checker | 完整性/数据准确性/格式/可读性审核、自动修正闭环、详细审核报告 |

每个 Agent 的“代码”由三层构成：行为层 `AGENTS.md`（角色、输入输出、约束、通信协议）、配置层 `openclaw.json` 注册项（脱敏片段见 `config/openclaw.agents.json`）、能力层 `skills/` 脚本。

### 4.2 Skill 脚本

- `csv-summary/csv_summary.py`：CSV 统计汇总（状态计数、均值、合计等）；
- `md-to-pdf/md_export.py`：Markdown→带样式 HTML，可选调用 Edge/Chrome headless 导出 A4 PDF；
- `md-lint/md_lint.py`：标题层级、表格列数、代码围栏、占位符等规则检查；实验四新增 `md_fix.py` 做行尾空格、标题空行、标题跳级、表格前空行等自动修正。

### 4.3 测试结果

`tests/run-tests.ps1` 驱动 6 个脚本用例（DATA-01~03、CHECK-01~02、WRITE-01），全部 PASS；`tests/run-agent-tests.ps1` 通过 `openclaw agent --json` 真实驱动 5 个 Agent，首轮因 DeepSeek 余额不足失败，充值后重跑全部成功（Manager 15.9s、Planner 5.3s、DataAgent 8.2s、Writer 7.6s、Checker 121s），对话与原始 JSON 保存在 `tests/logs/agent-*-01.*`。

## 五、模块三：多 Agent 协作

### 5.1 架构选择

核查 OpenClaw CLI 后确认：`openclaw agents team create` 只是预设团队脚手架，`--channel a2a` 是原生 A2A 通道，但难以保证固定流程与逐消息审计。因此采用**文件型消息总线 + 确定性工作流编排器**：底层每一步仍真实调用 `openclaw agent` CLI，上层由 `orchestrator/` 控制流程。

### 5.2 核心实现

- `bus.py`：`Message` 信封（msg_id/run_id/sender/receiver/msg_type/payload/in_reply_to 等）、`messages.jsonl` 台账、`events.jsonl` 事件流、`inbox/outbox/prompts/raw` 目录；
- `openclaw_runner.py`：subprocess 调用 CLI，解析 `result.payloads[0].text` 与模型/耗时元信息，瞬时错误重试；
- `workflow.py`：7 步主链路（user→manager→planner→data-agent→planner→writer→checker→manager），Checker 驳回时 Writer 修订并复审（上限 1 轮）；
- `report.py`：渲染人类可读的 `collaboration-log.md/csv`。

### 5.3 真实运行与调试

- `real-collab-04-pass`：7 次交接、0 修订、初审通过，模型总耗时约 46 秒；
- `real-collab-02-revision-loop`：驳回→修订→复审循环样例；
- 关键问题与修复：
  1. **Checker 超时**：首轮 Checker 调用 76 次工具后 `incomplete_turn` 超时。根因是默认 full 工具权限、长上下文与无篇幅约束。修复：数据内联、除 DataAgent 外禁止工具、每步字数上限、payload 截断、flash+thinking off、瞬时重试与尾步降级；
  2. **复审误判**：`parse_verdict` 把“无需修改”误判为“需修改”，改为先剔除该子串再匹配；
  3. **Writer 只写一章**：编排器让其只写“重点成果”，Checker 按全大纲审核导致驳回。改为要求完整报告、数据不足必须写明“需补充××数据”，严禁占位符；
  4. **Manager 虚构修订轮次**：汇总提示词注入真实交接数与修订轮次，杜绝幻觉。

时序图见 `docs/sequence-diagram.md`（含 `.mmd` 源），完整调试报告见 `docs/debug-report.md`。

## 六、模块四：完整智能办公协作系统

### 6.1 新增能力

1. **复杂需求解析**（`requirement.py`）：把自然语言解析为 `RequirementSpec`（部门、年份季度、数据域、输出格式、是否 PDF、重点项、场景映射），规则确定、可测试；
2. **多格式数据层**（`data_client.py`）：支持 CSV/TXT（自动识别分隔符）与 DOCX 表格（zip+XML 解析）；数据校验覆盖缺失值、主键重复、数值越界、枚举非法、请假≤出勤等；统计覆盖项目状态/完成度、考勤加班、成果分布、满意度均分/投诉率/排名；
3. **本地企业数据接口**（`tools/mock_enterprise_api.py`）：纯标准库 HTTP 服务，`/api/health`、`/api/domains`、`/api/<domain>` 返回 JSON；`DataProvider` 优先 HTTP、失败回退本地文件；
4. **PDF 导出**：`md_export.py --pdf` 调用 Edge headless，使用独立 `--user-data-dir` 并轮询文件落盘，解决浏览器已运行时打印丢失问题；
5. **Checker 自动修正与详细报告**：`md_fix.py` 先做格式机械修正，`md_lint.py` 机器检查，再由 Checker 做语义审核，合并为 `checker-audit-report.md`；
6. **异常处理与动态调度**：瞬时重试→备用模型 `deepseek-v4-pro`→规则兜底（`AGENT_DEGRADED` 事件）；数据域驱动大纲与取数范围。

### 6.2 两个测试场景（真实大模型运行）

| 场景 | 数据 | 结果 |
| --- | --- | --- |
| 技术部 2026 Q2（Markdown+PDF） | 5 个项目、5 人考勤、4 项成果 | 7 次交接、初审通过、0 修订；项目 2 完成/2 进行/1 未开始、平均完成度 58%；出勤合计 104 天、人均 20.8、加班 48h、请假 6 天；成果 4 项；PDF 约 172KB |
| 行政部 2026 Q1（满意度重点） | 6 项行政服务满意度 | 7 次交接、初审通过；均分 4.38、评价 1382 条、投诉 35 条、投诉率 2.5%；门禁 4.7 最高，办公用品 4.0/食堂 4.2 偏低且投诉集中（合计 21 条占六成），改进建议完整 |

数据不足的指标（延期、环比、考勤异常、样本回收率等）均按约束写“现有数据无法判定，需补充××数据”，未编造数字。运行证据归档于 `tests/logs/scenarios/tech-q2/` 与 `admin-q1/`，含协作日志、消息/事件台账、审核报告、成稿与 PDF。

### 6.3 测试与演示

- 数据层自测 `tests/test-data-tools.py`：20 项断言全部通过（含 DOCX 解析、脏数据校验、统计口径、进程内 HTTP 接口与回退）；
- Skill 回归 6 项全部 PASS；
- 实时中文进度面板（`orchestrator/progress.py`）：控制台实时显示交接、Agent 耗时、数据接口与校验、工具执行、模型切换、PDF 导出；
- 演示脚本与录屏分镜：`docs/demo-script.md`；系统开发文档：`docs/system-development.md`。

## 七、模块五：部署、稳定性与架构分析

1. **系统部署文档**：`docs/deployment.md`，含环境要求、安装、模型配置、Agent 注册、Gateway/开机自启、数据接口、一键运行、性能调优、30 分钟稳定性测试步骤、备份迁移与 FAQ；
2. **体系结构图**：`docs/architecture-diagram.svg`（可直接插入 Word）与 `docs/architecture-diagram.md`（Mermaid 可编辑源），覆盖 Gateway、5 个 Agent、Skills、Tools、数据接口、模型层与产物；
3. **架构分析报告**：`docs/architecture-analysis-report.md`，约 4000 字，涵盖设计思路、OpenClaw 应用、协作机制优劣、与传统 MAS/JADE 的对比、扩展性、安全性、性能稳定性与未来方向；
4. **稳定性测试**：`scripts/stability-test.py` 支持固定次数与 `--minutes 30` 时间模式；本机 30 轮浸泡全部 PASS（成功率 100%，平均 1.77s/轮，P95 1.82s），报告在 `tests/logs/stability/`；在线模型层 30 分钟浸泡步骤见部署文档第 8.2 节；
5. **答辩 PPT**：按本人安排暂不制作，后续可基于本报告与体系结构图快速生成。

## 八、主要问题与解决方法汇总

| # | 问题 | 根因 | 解决方法 |
| --- | --- | --- | --- |
| 1 | Dashboard 报 ECONNREFUSED 18789 | 旧计划任务指向丢失的 gateway.cmd | 管理员删除旧任务，`openclaw gateway install` 重建并启动 |
| 2 | `openclaw doctor/status` 报 fs-safe EACCES | 新版 fs-safe 私有目录 ACL 与杀软/受控访问兼容问题 | 判定不影响服务；文档记录 icacls/ XDG_CACHE_HOME 处理方式 |
| 3 | PowerShell 中 openclaw 命令失败 | 沙箱默认 Node v22，OpenClaw 要求 ≥24.16/26.1 | 每次会话前置 `D:\develop\node.js` 到 PATH，一键脚本自动探测 |
| 4 | CSV 首列表头读不出 | Excel 导出 UTF-8 BOM | 统一 `utf-8-sig` 读取 |
| 5 | Checker 复审超时（76 次工具调用） | full 工具权限 + 长上下文 + 无篇幅约束 | 数据内联、禁用多余工具、字数上限、截断、flash+off、重试与降级 |
| 6 | “无需修改”被误判为驳回 | 子串匹配命中“需修改” | 先剔除“无需修改/不需要修改”再判定 |
| 7 | Writer 只写一章导致反复驳回 | 编排指令与审核口径不一致 | 要求完整报告；数据不足显式标注，禁止占位符 |
| 8 | Manager 虚构修订轮次 | 缺少真实统计注入 | 汇总提示词注入交接数/修订轮次，要求严格引用 |
| 9 | DOCX 解析出 XML 残片 | 正则 `<w:t[^>]*>` 误匹配 `<w:tcW>` | 改为 `<w:t(?:\s[^>]*)?>` 边界匹配 |
| 10 | Edge 导出 PDF 偶发失败（退出码 0 无文件） | 浏览器已运行时 headless 委托给现有进程 | 独立临时 `--user-data-dir` + 轮询文件大小稳定 |
| 11 | mock 演练覆盖真实 outputs | 输出目录未按模式隔离 | mock 产物写入 `runs/<id>/outputs/`，真实产物仅由真实运行更新 |
| 12 | 进度面板不显示 | 监听器注册了实例而非 `handle`，异常被隔离吞掉 | 注册 `ProgressPrinter().handle`，并提供 `__call__` 兼容 |

## 九、交付物清单

- 完整源码：`orchestrator/`（编排、总线、数据、需求、进度、报告）、`agents/`（5 个 Agent 与 skills）、`tools/`（模拟接口、DOCX 样例生成）、`scripts/`（一键运行、稳定性测试）；
- 测试：`tests/test-data-tools.py`、`tests/run-tests.ps1`、`tests/run-agent-tests.ps1`、`tests/test-cases.md`；
- 真实日志：`tests/logs/agent-*`（实验二）、`tests/logs/collaboration/`（实验三）、`tests/logs/scenarios/`（实验四两场景）、`tests/logs/stability/`（实验五浸泡）；
- 文档：`README.md`、`docs/system-development.md`、`docs/deployment.md`、`docs/communication-protocol.md`、`docs/sequence-diagram.md/.mmd`、`docs/debug-report.md`、`docs/architecture-diagram.md/.svg`、`docs/architecture-analysis-report.md`、`docs/demo-script.md`、本报告；
- 最终产物：`outputs/tech-q2/`（Markdown+HTML+PDF）、`outputs/admin-q1/`（Markdown）；
- 代码仓库：<https://github.com/chaos20154/Office-report-agents-system>（main 分支，最新提交 `a18b6d8`）。

## 十、实验总结与收获

1. **对“Agent 开发”的理解从“写提示词”深化为“系统工程”**：一个可交付的 Agent 系统由行为定义、配置注册、技能脚本、工具运行时、消息契约、日志审计与容错降级共同构成，提示词只是其中一层。
2. **掌握了多 Agent 协作的工程落地方式**：在真实框架的原生能力不足以保证可审计流程时，用消息总线加确定性编排器补齐控制面，同时不脱离 OpenClaw 运行时。
3. **建立了“先 mock 后真实、先单测后端到端”的调试方法**：数据层 20 项断言与离线 mock 演练把代码 bug 与模型 API 抖动隔离，显著降低了排障成本。
4. **理解了 LLM-Agent 与传统 MAS 的异同**：LLM 带来通用语义能力，但确定性、可验证性与协议化仍需借鉴 JADE 等传统多智能体系统的消息规范、协调机制与审计思想。
5. **工程规范意识**：密钥不入库、提交前扫描、产物归档、Git 提交粒度清晰、文档与代码同步更新，这些习惯比单次运行成功更有长期价值。

## 附录：一键复现命令

```powershell
$env:Path = "D:\develop\node.js;" + $env:Path   # 按本机 Node 目录调整
python -m pip install -r requirements.txt
python tests/test-data-tools.py                  # 数据层 20 项自测
.\tests\run-tests.ps1                            # Skill 6 项回归
python -m orchestrator --scenario tech-q2        # 场景一（含 PDF）
python -m orchestrator --scenario admin-q1       # 场景二（满意度）
python scripts/stability-test.py --iterations 30 # 稳定性浸泡
```
