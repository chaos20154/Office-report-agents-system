# 多 Agent 协作调试报告（实验三）

- 实验环境：Windows 11、Node.js v26.13.0、OpenClaw CLI 2026.10.10、Python 3.13（仅标准库）、DeepSeek API（flash / v4-pro）
- 调试对象：`orchestrator/` 消息总线与协作编排器、5 个 Agent 的通信协议、真实端到端协作运行
- 说明：本报告只记录**实际遇到并处理过**的问题；实验二阶段的环境类问题在第 1 节一并归档。

## 一、问题总览

| # | 问题 | 现象 | 根因 | 解决方法 | 状态 |
|---|---|---|---|---|---|
| 1 | 指导书与真实环境不符 | 指导书要求 `pip install openclaw`、`python openclaw/gateway.py`、`config.yaml`、GitHub 8000 端口 | 指导书为 AI 生成的"想象中的 Python 版"，真实 OpenClaw 是 Node 版 | 以 `openclaw --help`、`openclaw.json`、CLI JSON 返回为准；代码按真实 CLI 实现 | 已解决 |
| 2 | Node 版本不符 | 沙箱默认 Node v22，运行 openclaw/npm 异常缓慢或报版本错误 | OpenClaw 要求 Node ≥24.16 <25 或 ≥26.1 | 每次运行前 `$env:Path="D:\develop\node.js;"+$env:Path`（v26.13.0）；编排器自动探测并前置该目录 | 已解决 |
| 3 | DeepSeek 余额不足 | 实验二 D/W/C 用例返回 `insufficient_balance_error` | 账户余额耗尽，模型请求被拒 | 充值后用 `run-agent-tests.ps1 -Force` 重跑，5 个用例全部通过；错误 JSON 曾如实落盘 | 已解决 |
| 4 | CSV 首行标题匹配失败 | 中文 CSV 第一行正则失配，统计脚本读不到列名 | PowerShell 7 `Set-Content -Encoding utf8` 写入 UTF-8 BOM | 两个读文件脚本统一改用 `encoding="utf-8-sig"` 读取 | 已解决 |
| 5 | **协作中 Agent 失控、超时** | 首次端到端运行（`real-collab-01`）Checker 复审时发起 **76 次工具调用**（exec/ls/read/sessions_history/sessions_search/write），最终 `incomplete_turn: Request timed out before a response was generated`，整轮中断 | Agent 默认 `tools.profile=full`，编排器只给了任务正文，未限制工具；长上下文下模型自行探索工作区与会话历史，陷入工具循环；同时 Writer 把"写一个章节"扩写成 7000 余字完整报告，上下文进一步膨胀 | 见 2.1 节四项加固；修复后第二次运行 `real-collab-02` 顺利完成 | 已解决 |
| 6 | 回复存档目录方向错误 | outbox 中回复文件出现在"发送方"目录，与"发件箱"语义相反 | `MessageBus.complete()` 误用 `incoming.sender` 作为归档目录 | 改为按**回复方** `incoming.receiver` 归档；日志渲染同步修改 | 已解决 |
| 7 | 审核结论无法结构化判定 | Checker 自由文本可能写"无需修改"，简单关键词匹配会误判为"需修改" | 审核结论是自然语言而非枚举字段 | `parse_verdict()` 先定位含"审核结果/结论"的首行，剔除"无需修改"后再匹配；无法判定时按 `unknown` 进入一轮修订，保证流程不卡死 | 已解决 |
| 8 | 长文层层传递导致上下文膨胀 | 首次运行各步回复 1.5k–8k 字符，planner 定稿达 8099 字符 | 模型倾向过度展开，且上游全文原样转发 | 消息正文超过 9000 字符自动截断并标注；每步提示词给出明确字数上限 | 已解决 |
| 9 | 模型耗时差异大 | Checker（v4-pro）单次审核 147.8s；flash 各步 22–78s | 不同模型推理时长与工具调用意愿不同 | 编排运行统一用 `deepseek-flash` + `--thinking off`（可通过 `--model-override` 改回 v4-pro）；超时设 300s 并对瞬时错误重试 1 次 | 已解决 |
| 10 | Git 换行符警告 | `git add` 时大量 `LF will be replaced by CRLF` | Windows 与仓库 `.gitattributes` 缺失 | 仅为提示，不影响内容；后续可补 `.gitattributes` 统一为 LF | 已知无害 |

## 二、重点问题调试过程

### 2.1 问题 5：Checker 复审工具循环导致 provider 超时

**时间线（来自 `runs/real-collab-01-timeout-evidence/events.jsonl`，保留为证据）：**

| 时间点 | 事件 | 模型/耗时 |
|---|---|---|
| 19:43 前后 | Manager 拆解完成 | flash，35.1s |
| — | Planner 大纲初稿 | flash，22.5s |
| — | DataAgent 统计 | flash，34.0s |
| — | Planner 定稿大纲（8099 字符，过度展开） | flash，32.3s |
| — | Writer 初稿（5010 字符） | flash，32.6s |
| — | Checker 初审：正确输出"审核结果：需修改"（672 字符，指出缺第 3、4 章与引用错位） | v4-pro，147.8s |
| — | Writer 修订：输出 7115 字符的完整长报告 | flash，78.2s |
| 19:51 | Checker 复审：连续 76 次工具调用后超时失败 | v4-pro，CLI 退出码 1 |

失败返回的关键错误：

```json
{
  "kind": "incomplete_turn",
  "message": "Request timed out before a response was generated. Please try again, or increase `agents.defaults.timeoutSeconds` in your config.",
  "timeoutPhase": "provider",
  "toolSummary": { "calls": 76, "tools": ["exec","ls","read","sessions_history","sessions_search","write"], "failures": 7 }
}
```

**原因分析：**

1. **工具权限过大（主因）**：5 个 Agent 继承默认 `tools.profile="full"`，拥有 exec、文件读写、会话搜索等工具。编排器的提示词只说"审核稿件"，没有要求"只基于消息正文"，Checker 在复审时选择去工作区读文件、翻历史会话，工具调用次数失控，最终超过 provider 超时。
2. **输出边界缺失（诱因）**：任务是"写重点工作成果一章"，但提示词没有字数和章节范围约束，Planner/Writer 逐级扩写为完整分析报告，Checker 面对超长稿件进一步触发探索行为。
3. **缺少失败隔离**：复审异常直接抛出，导致 Manager 汇总步骤没有执行，整轮日志停在 M-008。

**解决措施（已落到 `orchestrator/` 代码）：**

1. **数据内联 + 工具最小化**：编排器读取 CSV 原文直接放进 `DATA_REQUEST` 消息；除 DataAgent 保留"仅允许 read 指定 CSV 一次"的例外，其余 Agent 在提示词中被明确禁止调用 exec/read/write/sessions_* 等任何工具，只基于消息正文作答（`workflow.py::_build_prompt`）。
2. **篇幅与格式硬约束**：每一步通过 `LENGTH_HINTS` 限定字数与结构（如 Writer ≤700 字、只写一章；Checker ≤450 字且首行必须是结论）。
3. **上下文截断**：单条消息超过 9000 字符自动截断，避免长文层层放大。
4. **模型与推理参数**：协作运行默认 `deepseek-flash` 并传 `--thinking off`，显著缩短耗时；需要更高质量时可用 `--model-override deepseek/deepseek-v4-pro` 切换。
5. **瞬时错误重试**：`openclaw_runner.py` 对 `timed out / incomplete_turn / 502/503/504 / rate limit` 等临时错误自动重试 1 次（间隔 5s）；余额不足等确定性错误不重试，立即报错。
6. **尾步降级，保证日志完整**：复审仍失败时记录 `RECHECK_FAILED` 事件，以"初审意见 + 修订稿"继续交给 Manager；Manager 汇总失败时用 Writer 稿件兜底，`messages.jsonl`、`events.jsonl` 与 Markdown/CSV 日志始终完整落盘。

**验证结果（三轮真实运行迭代）：**

| 运行 | 交接数 | 模型总耗时 | 结果 | 暴露的问题 |
|---|---:|---:|---|---|
| `real-collab-01` | 8（第 9 步失败） | 约 10 分钟（Checker 147.8s + 复审超时） | 复审超时中断 | 工具循环、输出失控（见上） |
| `real-collab-02` | 9（含 1 轮修订） | 约 59s（每步 4.8–16.6s） | 复审仍判"需修改" | 工具/耗时问题已解决，但暴露出**流程范围不一致**：编排器让 Writer 只写"重点工作成果"一章，Checker 却按完整大纲审全部章节；Writer 对数据不支持的"问题/计划"章留下"待补充"占位符，被 Checker 正确驳回 |
| `real-collab-03` | 7（无修订） | 约 47s（每步 4.4–16.2s） | **初审通过** | 发现 Manager 汇总时虚构"经历修订"（实际 0 轮） |
| `real-collab-04` | 7 | 见 `tests/logs/collaboration/` | 初审通过，汇总统计如实 | 最终归档版本 |

针对第二轮问题的修复：

1. Writer 改为按定稿大纲写**完整报告**（≤1500 字），不再只写一章；
2. 明确"数据不足"的处理方式：延期、工时、日期等无法支撑的内容必须写"现有数据无法判定，需补充××数据"，**严禁"待补充/TODO/XXX/略"占位符**；
3. Checker 审核提示词中特别强调"进行中 2 项、未开始 1 项是两个状态，不得合并"，防止计数误判；
4. Manager 汇总时把真实交接数、修订轮次、终审结论作为"协作统计"显式注入，并要求严格引用、不得虚构。

`real-collab-02` 的"驳回→修订→复审"完整过程作为**修订循环示例**归档在 `tests/logs/collaboration/real-collab-02-revision-loop/`；`real-collab-04` 作为**一次通过主流程**归档在 `tests/logs/collaboration/real-collab-04-pass/`。

### 2.2 问题 6：outbox 归档方向

`bus.complete(incoming, reply)` 中，`incoming` 是"接收方收到的消息"，回复由 `incoming.receiver` 产生，因此回复应存入 `outbox/<receiver>/`。初版误写成 `outbox/<sender>/`，导致"Checker 的审核意见"出现在 `outbox/writer/` 下。已修正，并同步修改 `report.py` 的日志渲染路径。

### 2.3 问题 7：审核结论解析

Checker 输出是自然语言，可能出现"审核结果：通过（无需修改）"。初版直接用 `需修改` 关键词匹配，会把"无需修改"误判为驳回。现 `parse_verdict()` 先定位结论行，剔除"无需修改/不需要修改"后再用正则判定；结论缺失或无法识别时返回 `unknown`，工作流按"一轮修订"处理，既不盲目通过也不无限循环。

## 三、优化措施与后续改进

1. **可复现与可审计**：每次运行独立 `run-id`，消息台账 JSONL 只追加、事件流完整，`inbox/outbox/prompts/raw` 全量留存；`--mock` 模式不调用模型即可演练正常链路与"驳回-修订"循环，可纳入 CI。
2. **断点续跑（待实现）**：当前失败后需整轮重跑。可基于 `events.jsonl` 中已完成的 `AGENT_REPLY` 事件跳过对应步骤，从失败的交接继续，节省 token 与时间。
3. **工具权限硬隔离（待实现）**：目前"禁用工具"是提示词层软约束，模型理论上仍可调用。生产环境应在 `openclaw.json` 的 `agents.entries.<id>.tools` 中按角色配置 `deny` 列表或最小权限 `profile`（如 Checker 仅保留只读），实现系统级隔离。
4. **原生协作能力对比**：OpenClaw 提供 `openclaw agents team create`（预设 coordinator+specialists 团队脚手架）、`sessions_spawn` 子 Agent 调用和 `--channel a2a`（Agent-to-Agent 协议）。本实验选择显式消息总线，是因为课程要求固定流程、逐消息审计与时序图；后续可把 `MessageBus` 的文件实现替换为 A2A/消息队列，工作流代码不变。
5. **并行化**：当前为线性链路；Planner 产出数据需求后，数据统计与"问题清单整理"等无依赖步骤可并行派发，缩短总耗时。
6. **成本与质量分工**：生成类步骤用 flash（快、便宜），审核类可保留 v4-pro（判断更稳）；可对重复的 CSV 统计结果做缓存，避免同一数据重复调用。
7. **可观测性**：消息总线可增加 Web 看板实时展示消息流转，或把 JSONL 导入 SQLite 支持按 `correlation_id` 检索；时序图可由 `events.jsonl` 自动生成 Mermaid，避免手工维护。
8. **跨平台**：当前编排器在 Windows 上通过 `shutil.which` 解析 `openclaw.cmd`；在 Linux/macOS 上会自动使用 `openclaw`，Node 目录探测逻辑可改为读取 `PATH` 与 `OPENCLAW_NODE_DIR` 环境变量。

## 四、调试心得

- **Agent 不是"调用一个函数"**：它是带工具、带会话记忆、可能偏离指令的自主进程。多 Agent 系统的可靠性主要来自**明确的消息契约、最小工具权限、输出边界和失败降级**，而不是"把提示词写得更客气"。
- **日志要在第一次运行时就做全**：`messages.jsonl` + `events.jsonl` + 原始 CLI JSON 让本次超时问题可以完整复盘，而不是靠回忆。
- **先 mock 再真实**：编排逻辑（路由、修订循环、日志渲染）用离线模拟几分钟即可验证；真实模型只用于验证语义与质量，避免把 API 抖动和代码 bug 混在一起排查。

## 五、实验四补充调试记录

### 5.1 DOCX 表格解析把 `<w:tcW>` 当成 `<w:t>`（真 bug）

- **现象**：`tests/test-data-tools.py` 读取 `sample-table.docx` 时，表头第一个单元格内容变成 `<w:tcPr><w:tcW w:type="dxa" .../>...<w:t>事项` 这样的 XML 残片。
- **根因**：正则 `<w:t[^>]*>(.*?)</w:t>` 中 `<w:t` 会匹配 `<w:tcW .../>` 的前缀，`[^>]*>` 一路吃到 `<w:tcW>` 的结束 `>`，导致捕获起点错位。
- **解决**：要求标签名后必须是空白属性或直接 `>`：`<w:t(?:\s[^>]*)?>(.*?)</w:t>`。段落文本提取处同步修复。
- **教训**：解析 OOXML 这类带命名空间的标签时，标签名边界要显式约束；优先用 `python-docx` 或 XML 解析器，正则只作轻量兜底。

### 5.2 测试期望值错误（非代码 bug）

首轮数据层自测 16/19：脏数据用例误把“缺失值、非法枚举”也算作 error（设计上它们是 warning），投诉总数手工算成 33（实际 12+3+2+7+9+2=35）。修正断言为“error≥2 且 warning≥2”、投诉=35 后 20/20 通过。说明测试本身也要核对口径，不能把错误预期当成程序缺陷。

### 5.3 Edge 无头打印 PDF 偶发“退出码 0 但文件不存在”

- **现象**：编排器调用 `md_export.py --pdf` 返回失败（退出码 2），但手动在终端执行同一条命令却能生成 PDF；失败后稍后查看目录，PDF 又出现了。
- **根因**：用户正在使用 Edge，`--headless` 打印命令会把任务委托给已运行的浏览器实例并立即返回；默认用户数据目录被占用时，打印任务可能延迟落盘或丢失。
- **解决**：① 每次打印使用独立临时目录 `--user-data-dir=<tempfile.mkdtemp()>`；② 进程退出后轮询等待 PDF 出现且文件大小连续两次稳定（最多 15 秒）；③ 增加 `--headless=new`、`--no-first-run` 等参数。修复后编排器内自动导出稳定成功（技术部 PDF 约 172 KB）。

### 5.4 Markdown 表格渲染降级

- **现象**：未安装 `markdown` 库时，`md_export.py` 降级为 `<pre>` 原样展示，PDF 中表格是纯文本。
- **解决**：`python -m pip install markdown`（纯 Python 小包），启用 `tables`、`fenced_code` 扩展；`requirements.txt` 中补充该可选依赖说明（无库时仍可生成 HTML，不阻断流程）。

### 5.5 真实运行结果

两个规定场景均在**首轮审核通过、0 修订**：技术部 Q2 7 次交接（flash，thinking=off），数据与 CSV 逐项一致并成功导出 PDF；行政部 Q1 7 次交接，满意度统计（4.38 / 1382 / 35）与投诉率、排名分析正确。运行证据归档于 `tests/logs/scenarios/`。异常处理链路（重试、备用模型 `deepseek-v4-pro`、`AGENT_DEGRADED` 兜底）已在代码中实现，正常余额下未触发；历史超时故障与修复见本报告第一节（COLLAB-05）。
