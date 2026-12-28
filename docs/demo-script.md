# 演示视频脚本与录屏分镜（实验四）

> 说明：演示视频需要在**你自己的电脑上录屏**（推荐 OBS Studio / Windows 自带 `Win+G` / PowerPoint 录屏）。本脚本给出逐字解说、操作步骤与预计时长，总时长约 **6–8 分钟**。建议提前跑通一次，录屏时使用新的 `--run-id` 以获得干净日志。
>
> 录屏前准备：关闭无关通知；浏览器打开 Dashboard `http://127.0.0.1:18789/` 备用；PowerShell 窗口字体调大（建议 16px 以上）；确认 DeepSeek 余额充足。

---

## 0. 开场（30 秒）

**画面**：仓库主页（GitHub 或本地文件夹），展示目录结构。

**解说词**：
> 大家好，这是我们基于 OpenClaw 开发的多 AI Agent 智能办公协作系统。系统包含项目经理、规划师、数据工程师、撰稿人、审核员五个 Agent，使用 Python 编排器通过 OpenClaw CLI 驱动它们协作，支持多格式数据读取、本地数据接口、数据校验、Markdown/PDF 报告导出和自动审核。下面演示两个测试场景。

---

## 1. 环境与系统架构（1 分钟）

**操作**：

1. PowerShell 执行 `node -v`、`openclaw --version`、`python --version`；
2. 浏览器打开 `http://127.0.0.1:18789/`，展示 Dashboard 中 5 个 Agent（若 Dashboard 未列出，切到 `agents/` 目录展示 `AGENTS.md` 与 `skills/`）；
3. 打开 `docs/system-development.md`，展示架构图与五 Agent 职责表。

**解说词**：
> OpenClaw 是 Node 版的 Agent 运行框架，我们通过 `openclaw.json` 注册 Agent，用 `AGENTS.md` 定义岗位，用 skills 扩展动手能力；Python 编排器负责固定协作流程、消息审计和工具执行。

---

## 2. 数据层与本地接口（1.5 分钟）

**操作**：

```powershell
python tests/test-data-tools.py
```

展示 `20 通过，0 失败`。然后手动启动接口：

```powershell
python tools/mock_enterprise_api.py --data-dir tests/data/tech-q2 --port 8765
```

浏览器依次打开：

- `http://127.0.0.1:8765/api/health`
- `http://127.0.0.1:8765/api/projects`

**解说词**：
> 数据层支持 CSV、TXT、DOCX，能做缺失值、主键重复、数值越界、枚举和业务逻辑校验，并自动统计项目状态、考勤加班、成果分布。这个本地 HTTP 服务模拟企业数据接口，编排器优先调接口，失败自动回退本地文件。

**可选展示**：打开 `tests/data/formats/dirty-projects.csv`，对照自测输出中的 error/warning，说明“脏数据会被拦截而不是直接写进报告”。

---

## 3. 场景一：技术部 2026 Q2（2 分钟）

**操作**（新窗口，接口可由编排器自动拉起，无需手动启动）：

```powershell
python -m orchestrator --scenario tech-q2 --run-id demo-tech
```

录屏重点：

1. 开头打印的**需求解析结果**：部门、周期、数据域、输出格式 PDF；
2. 控制台内置的**实时中文进度面板**：每一次 `交接 #编号 谁→谁：主题`、Agent 思考计时、模型/耗时/字数、数据接口调用与校验结果、工具执行、PDF 导出都会即时滚动（无需另开窗口）；
3. 运行结束打印的审核结论、交接数、PDF 路径。

> 若想同时展示底层事件流，可另开一个 PowerShell 窗口执行
> `Get-Content "runs\<run-id>\events.jsonl" -Wait -Tail 0`，与面板对照讲解。

**解说词**：
> 我们只给了一句自然语言需求，系统先解析出“技术部、2026 年第二季度、项目进度+考勤+成果、需要 PDF”。随后 Manager 分派、Planner 出大纲、DataAgent 通过数据接口取数并校验、Planner 定稿、Writer 写完整报告，再经过格式自动修正、机器检查和 Checker 语义审核。

**产物展示**：

1. 打开 `outputs/tech-q2/技术部-2026年第二季度-工作汇报.md`，指出关键数字：5 个项目（已完成 2、进行中 2、未开始 1，平均完成度 58%）、出勤合计 104 天/人均 20.8、加班 48 小时、请假 6 天、成果 4 项；数据不足的延期、环比等指标明确写“无法判定，需补充数据”，没有编造；
2. 打开同名 **PDF**，展示表格样式与 A4 排版；
3. 打开 `runs/demo-tech/checker-audit-report.md`，展示机器修正、md_lint 结果和 Checker 逐条语义审核意见；
4. 打开 `runs/demo-tech/collaboration-log.md`（或 `messages.jsonl`），展示 M-001 到 M-007 的完整消息收发记录。

---

## 4. 场景二：行政部 2026 Q1 满意度（1.5 分钟）

**操作**：

```powershell
python -m orchestrator --scenario admin-q1 --run-id demo-admin
```

**产物展示**：

1. `outputs/admin-q1/行政部-2026年第一季度-工作汇报.md`；
2. 重点展示“行政服务满意度”章节：均分 **4.38**、评价 **1382** 条、投诉 **35** 条、投诉率 2.5%；门禁与安保 4.7 最高，办公用品 4.0、食堂 4.2 偏低且投诉集中（合计 21 条占六成），并给出改进方向；
3. 同样展示审核报告与协作日志。

**解说词**：
> 第二个场景需求强调“突出满意度”，解析器识别出重点关注项，Planner 把满意度设为重点章节，Writer 做了排名、投诉率和问题集中度分析。

---

## 5. 异常处理与可审计性（1 分钟，可选但加分）

**操作**：

1. 展示 `docs/debug-report.md` 中实验三/四的真实问题与解决（Checker 超时、BOM 导致表头失配、Edge 无头打印 PDF 丢文件、docx 正则误匹配 `<w:tcW>` 等）；
2. 如时间允许，演示离线 mock 全链路（不花模型费用）：
   ```powershell
   python -m orchestrator --mock --scenario tech-q2
   ```
   说明 `--mock-reject-once` 可制造“Checker 驳回→Writer 修订→复审通过”的循环，归档样例见 `tests/logs/collaboration/real-collab-02-revision-loop/`；
3. 展示 `docs/sequence-diagram.md` 时序图。

**解说词**：
> 系统对瞬时错误会重试，主模型故障会切换备用模型，单步失败有规则兜底并记录 AGENT_DEGRADED 事件；所有消息、提示词、模型原始响应和工具输出都落盘，可回放、可审计。

---

## 6. 收尾（20 秒）

**画面**：GitHub 仓库页面，展示提交记录、README、`outputs/` 与 `tests/logs/`。

**解说词**：
> 全部代码、测试、日志、时序图、调试报告和演示产物已提交到 GitHub。演示完毕，谢谢。

---

## 录屏检查清单

- [ ] 两个场景都真实运行成功（`审核结论：pass`），PDF 能正常打开；
- [ ] 日志目录中 `messages.jsonl`、`events.jsonl`、`checker-audit-report.md` 存在；
- [ ] 报告数字与 `tests/data/` 原始 CSV 一致（可提前对照）；
- [ ] 画面中**没有**出现 API Key、Gateway token、`openclaw.json` 全文；
- [ ] 视频文件命名建议：`实验四-多Agent智能办公协作系统-演示视频.mp4`；
- [ ] 若现场网络/余额异常，可改用 `tests/logs/scenarios/` 中已归档的真实运行产物录屏讲解，不要临时 mock 冒充真实运行。
