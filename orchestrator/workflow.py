# -*- coding: utf-8 -*-
"""
多 Agent 协作工作流（实验三）。

固定协作链路（与实验指导书的 5 个角色一一对应）：

    用户任务
      → Manager 接收并拆解（TASK_ASSIGN）
      → Planner 产出大纲与数据需求（DATA_REQUEST）
      → DataAgent 读取 CSV 并统计（DATA_RESULT）
      → Planner 结合真实数据定稿大纲（OUTLINE_HANDOFF）
      → Writer 撰写汇报片段（DRAFT_HANDOFF）
      → Checker 审核（REVIEW_RESULT）
          ├─ 通过 → Manager 汇总交付（FINAL_REPORT）
          └─ 需修改 → Writer 修订 → Checker 复审（最多 1 轮）

所有交接都通过 MessageBus 传递消息信封；每次 Agent 调用都经 OpenClaw CLI 真实执行
（--mock 时使用内置离线回复，用于无 API 额度时演练流程与生成日志）。

工程约束（实测踩坑后加入，见 docs/debug-report.md）：
- 编排器把所需数据直接内联进消息，Agent 原则上不调用工具，避免陷入文件/会话探索；
- 每步限定输出篇幅与格式，防止模型把“写片段”扩写成完整长报告；
- 复审、汇总等非关键尾步失败时降级处理，保证完整通信日志仍可落盘。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .bus import MessageBus, now_iso
from .openclaw_runner import AgentRunError, run_agent

ROLE_NAMES = {
    "manager": "项目经理 ManagerAgent",
    "planner": "规划师 PlannerAgent",
    "data-agent": "数据工程师 DataAgent",
    "writer": "撰稿人 WriterAgent",
    "checker": "审核员 CheckerAgent",
    "user": "用户",
}

# 单条消息正文上限，防止上游长文层层膨胀导致上下文超时
MAX_PAYLOAD_CHARS = 9000

# 每一步的篇幅约束（中文“字”）
LENGTH_HINTS = {
    "manager_intake": "不超过 500 字，分派表格不超过 7 行",
    "planner_outline": "不超过 600 字，大纲控制在 4-5 个章节，只列标题与要点",
    "data_request": "不超过 350 字，只给统计结论与必要表格",
    "planner_final": "不超过 700 字，给出可直接撰稿的章节大纲",
    "writer_draft": "不超过 1500 字，按定稿大纲写完全部章节；严禁“待补充/TODO/XXX”等占位符",
    "checker_review": "不超过 450 字；第一行必须是审核结论，随后按 4 条清单简述问题",
    "writer_revise": "不超过 1500 字，输出完整修订稿，清除全部占位符，只改审核指出的问题",
    "checker_recheck": "不超过 450 字；第一行必须是审核结论",
    "manager_final": "不超过 500 字，先给协作过程一句话，再给最终成稿",
}

# ---------------------------------------------------------------------------
# 离线演练用的模拟回复（--mock）。内容与 tests/data/project-progress.csv 一致。
# ---------------------------------------------------------------------------

MOCK = {
    "manager_intake": """## 任务拆解：季度工作汇报

| 步骤 | 负责 Agent | 产出 |
|---|---|---|
| 1 | Planner | 汇报大纲 + 数据需求清单 |
| 2 | DataAgent | 项目进度 CSV 的结构化统计 |
| 3 | Planner | 结合数据的定稿大纲 |
| 4 | Writer | “重点工作成果”汇报片段 |
| 5 | Checker | 完整性与 Markdown 格式审核 |
| 6 | Manager | 汇总交付 |

请 Planner 先输出大纲并明确需要 DataAgent 提供哪些统计指标。""",

    "planner_outline": """## 汇报大纲（初稿）

1. 工作概述：本季度总体推进情况
2. 重点工作成果：按项目列出状态、完成度与已完成事项
3. 存在问题：进行中项目的风险与阻塞
4. 下一步计划：未开始项目启动安排、在途项目收尾节点

### 数据需求清单
- 项目总数与已完成/进行中/未开始数量
- 各项目完成度（百分比）""",

    "data_stats": """## 数据统计结果（来源：project-progress.csv）

- 数据行数：5 行
- 状态分布：已完成 2 项、进行中 2 项、未开始 1 项
- 完成度分布：100% 有 2 项，60%、30%、0% 各 1 项
- 项目明细：课程PPT制作 100%（已完成）；实验室值班 100%（已完成）；OpenClaw多Agent实验 60%（进行中）；文献综述 30%（进行中）；期末论文 0%（未开始）
- 未发现缺失值或读取异常。""",

    "planner_final": """## 定稿大纲（已嵌入真实数据）

1. 工作概述：本季度共推进 5 项工作，已完成 2 项（40%），进行中 2 项，未开始 1 项。
2. 重点工作成果：
   - 已完成：课程PPT制作、实验室值班（均 100%）
   - 推进中：OpenClaw多Agent实验 60%、文献综述 30%
   - 未启动：期末论文 0%
3. 存在问题：多 Agent 协作链路仍在调试；文献综述进度偏慢（30%）；期末论文尚未启动。
4. 下一步计划：完成多 Agent 联调并提交实验报告；加快文献综述；启动期末论文开题。""",

    "writer_draft": """# 2026 年第四季度工作汇报

## 一、工作概述

本季度共推进项目 5 项，其中已完成 2 项（40%）、进行中 2 项、未开始 1 项。

## 二、重点工作成果

| 序号 | 项目 | 状态 | 进度 |
|---|---|---|---|
| 1 | 课程PPT制作 | 已完成 | 100% |
| 2 | 实验室值班 | 已完成 | 100% |
| 3 | OpenClaw多Agent实验 | 进行中 | 60% |
| 4 | 文献综述 | 进行中 | 30% |
| 5 | 期末论文 | 未开始 | 0% |

## 三、存在问题

- OpenClaw多Agent实验进度 60%，协作链路仍在联调。
- 文献综述进度 30%，偏慢；期末论文尚未启动。
- 现有数据无日期、工时与优先级字段，延期天数、投入工时等指标无法判定，需补充数据。

## 四、下一步计划

- 完成多 Agent 协作联调并提交实验报告；加快文献综述；启动期末论文。
- 补充计划/实际完成日期与工时字段，以便后续计算延期率与投入产出。""",

    "checker_pass": """审核结果：通过

1. 完整性：重点工作成果章节齐备，含总览表与分类说明。
2. 数据一致性：5 个项目名称、状态、百分比与 project-progress.csv 完全一致，无编造数字。
3. 格式规范：标题层级正确，表格列数一致，无 TODO 占位。
4. 可读性：表述简洁，可直接进入汇报成稿。""",

    "checker_reject": """审核结果：需修改

1. 完整性：缺少“存在问题”和“下一步计划”两个章节。
2. 数据一致性：表格数据与统计结果一致，该项通过。
3. 格式规范：Markdown 表格格式正确。

请 Writer 补充第 3、4 章后重新提交审核。""",

    "writer_revision": """## 二、重点工作成果

（初稿内容保留，略。）

## 三、存在问题

- OpenClaw 多 Agent 协作链路仍在联调，消息路由与超时处理需要完善。
- 文献综述进度为 30%，低于预期，需要加快资料整理。
- 期末论文尚未启动，存在后续集中赶工风险。

## 四、下一步计划

- 完成多 Agent 协作流程联调并提交实验报告；
- 两周内将文献综述推进至 70%；
- 本周内确定期末论文选题与开题时间。""",

    "manager_final": """## 协作完成总结

本次任务由 Manager 拆解、Planner 规划、DataAgent 统计、Writer 撰稿、Checker 审核，共完成 7 次 Agent 交接（含 1 轮修订）。

最终交付：《季度工作汇报》重点工作成果章节，数据全部来自 project-progress.csv，经 Checker 审核通过。

> 完整消息往来见 runs 目录下 messages.jsonl 与 collaboration-log.md。""",
}


def parse_verdict(text: str) -> str:
    """
    从 Checker 自由文本中判定审核结论。
    返回 pass / reject / unknown。先看含“审核结果/结论”的首行，避免被“无需修改”误判。
    """
    for line in text.splitlines():
        if ("审核结果" in line) or ("结论" in line and ("通过" in line or "修改" in line)):
            clean = line.replace("无需修改", "").replace("不需要修改", "")
            if re.search(r"需修改|不通过|驳回|待修改|不合格", clean):
                return "reject"
            if "通过" in clean:
                return "pass"
    clean_all = text.replace("无需修改", "").replace("不需要修改", "")
    if re.search(r"不通过|驳回|需修改|待修改|不合格", clean_all):
        return "reject"
    if "通过" in clean_all:
        return "pass"
    return "unknown"


class CollaborationWorkflow:
    def __init__(
        self,
        bus: MessageBus,
        data_file: Path,
        timeout: int = 300,
        mock: bool = False,
        mock_reject_once: bool = False,
        model_override: str | None = "deepseek/deepseek-flash",
        thinking: str | None = "off",
    ):
        self.bus = bus
        self.data_file = data_file
        self.timeout = timeout
        self.mock = mock
        self.mock_reject_once = mock_reject_once
        self.model_override = model_override
        self.thinking = thinking
        self.revision_count = 0
        self.steps: list[dict[str, Any]] = []
        self.final_draft = ""
        self.verdict = "unknown"

    # ---------- 单次交接 ----------

    def _build_prompt(self, msg, instruction: str, length_hint: str, allow_tools: bool) -> str:
        tool_rule = (
            "本次数据已内联在消息正文中。禁止调用 exec、read、write、sessions_history、"
            "sessions_search 等任何工具，禁止读取其他文件或历史会话，直接基于正文作答。"
            if not allow_tools
            else "如正文数据不足以完成统计，允许且仅允许使用 read 工具读取指定的那一个 CSV 文件一次；"
                 "禁止 exec、禁止 sessions_* 会话工具、禁止读取任何其他文件。"
        )
        return f"""你是 OpenClaw 多 Agent 协作系统中的 {ROLE_NAMES.get(msg.receiver, msg.receiver)}。

【通信协议】你收到的是一条消息信封。请只输出消息正文（Markdown），不要输出 JSON 信封、不要复述本说明、不要寒暄。

【收到的消息】
- 消息编号：{msg.msg_id}
- 发件人：{ROLE_NAMES.get(msg.sender, msg.sender)}（{msg.sender}）
- 消息类型：{msg.msg_type}
- 主题：{msg.subject}
- 关联编号：{msg.correlation_id}
- 回复自：{msg.in_reply_to or '无（新会话）'}

【消息正文】
{msg.payload}

【本步任务】
{instruction}

【输出与工具约束（必须遵守）】
1. {tool_rule}
2. 只输出最终 Markdown 正文；不要输出 JSON、不要复述指令、不要写“收到/好的”之类开场白。
3. 篇幅：{length_hint}。宁可简短切题，也不要扩写成完整长报告。
4. 所有数字只能使用消息正文中出现的，不得估算、补全或编造。
"""

    def handoff(
        self,
        step: str,
        sender: str,
        receiver: str,
        msg_type: str,
        subject: str,
        payload: str,
        instruction: str,
        correlation_id: str,
        in_reply_to: str | None = None,
        mock_key: str | None = None,
        allow_tools: bool = False,
    ) -> tuple[Any, dict[str, Any]]:
        """发送消息 -> 调用接收方 Agent -> 记录回复，返回 (消息, 执行元数据)。"""
        if len(payload) > MAX_PAYLOAD_CHARS:
            payload = payload[:MAX_PAYLOAD_CHARS] + "\n\n……（上游内容过长，已截断，仅保留前 9000 字符）"

        msg = self.bus.send(
            sender=sender,
            receiver=receiver,
            msg_type=msg_type,
            subject=subject,
            payload=payload,
            correlation_id=correlation_id,
            in_reply_to=in_reply_to,
        )
        prompt = self._build_prompt(
            msg, instruction, LENGTH_HINTS.get(step, "简洁输出"), allow_tools
        )
        prompt_path = self.bus.save_prompt(f"{step}-{msg.msg_id}", prompt)
        self.bus.receive(msg)
        self.bus.event("AGENT_START", step=step, agent=receiver, msg_id=msg.msg_id)

        mock_text = None
        if self.mock:
            mock_text = MOCK.get(mock_key or step, f"[mock] {receiver} 已收到 {msg.msg_id}")
            if step == "checker_review" and self.mock_reject_once and self.revision_count == 0:
                mock_text = MOCK["checker_reject"]

        result = run_agent(
            agent_id=receiver,
            prompt_file=prompt_path,
            session_key=f"{self.bus.run_id}-{step}-{msg.msg_id}",
            timeout=self.timeout,
            mock_reply=mock_text,
            model=self.model_override,
            thinking=self.thinking,
        )

        if result.get("raw"):
            self.bus.save_raw(f"{step}-{msg.msg_id}", result["raw"])
        self.bus.complete(
            msg,
            result["text"],
            {"model": result["model"], "duration_ms": result["duration_ms"], "run_id": result.get("run_id")},
        )
        self.bus.event(
            "AGENT_END",
            step=step,
            agent=receiver,
            msg_id=msg.msg_id,
            model=result["model"],
            duration_ms=result["duration_ms"],
        )
        self.steps.append(
            {
                "step": step,
                "msg_id": msg.msg_id,
                "from": sender,
                "to": receiver,
                "type": msg_type,
                "subject": subject,
                "model": result["model"],
                "duration_ms": result["duration_ms"],
                "reply_chars": len(result["text"]),
            }
        )
        return msg, result

    # ---------- 主流程 ----------

    def run(self, user_task: str) -> dict[str, Any]:
        corr = self.bus.run_id
        self.bus.event("WORKFLOW_START", run_id=corr, mock=self.mock, data_file=str(self.data_file))

        # 1. 用户 -> Manager
        m1, r1 = self.handoff(
            "manager_intake", "user", "manager", "USER_TASK", "用户下达季度汇报任务",
            user_task,
            "接收用户需求，拆解为可执行任务并给出分派计划（表格），说明每个 Agent 的产出。",
            corr, mock_key="manager_intake",
        )

        # 2. Manager -> Planner
        m2, r2 = self.handoff(
            "planner_outline", "manager", "planner", "TASK_ASSIGN", "经理分派：产出汇报大纲与数据需求",
            r1["text"],
            "根据经理的分派计划，输出汇报大纲（章节结构+每章要点）和需要 DataAgent 提供的数据需求清单。",
            corr, in_reply_to=m1.msg_id, mock_key="planner_outline",
        )

        # 3. Planner -> DataAgent（编排器内联 CSV 原文，保证不依赖工具也能统计）
        csv_text = self.data_file.read_text(encoding="utf-8-sig")
        data_payload = (
            f"{r2['text']}\n\n【数据文件】{self.data_file.name}\n"
            f"【CSV 原始内容（可直接统计，无需再读文件）】\n```csv\n{csv_text}\n```"
        )
        m3, r3 = self.handoff(
            "data_request", "planner", "data-agent", "DATA_REQUEST", "规划师请求项目进度统计数据",
            data_payload,
            "请基于内联的 CSV 内容输出：数据行数、状态分布、完成度分布及任何异常。"
            "只报告文件中真实存在的数字，不要编造。",
            corr, in_reply_to=m2.msg_id, mock_key="data_stats", allow_tools=True,
        )

        # 4. DataAgent -> Planner（定稿大纲）
        m4, r4 = self.handoff(
            "planner_final", "data-agent", "planner", "DATA_RESULT", "数据结果回传：请结合数据定稿大纲",
            f"【数据统计结果】\n{r3['text']}\n\n【初稿大纲】\n{r2['text']}",
            "结合真实统计数据，输出可直接交给 Writer 的定稿大纲（含全部章节），每个章节标注将引用的数据。"
            "问题与计划章节只能基于已知事实（未完成项、完成度、状态分布）展开；"
            "数据源不支持的内容（如延期天数、工时、具体日期）要在大纲中标注为“数据不足，需说明无法判定”，"
            "不得虚构具体措施、日期或数字。",
            corr, in_reply_to=m3.msg_id, mock_key="planner_final",
        )

        # 5. Planner -> Writer
        m5, r5 = self.handoff(
            "writer_draft", "planner", "writer", "OUTLINE_HANDOFF", "大纲与数据交接：撰写完整工作汇报",
            f"【定稿大纲】\n{r4['text']}\n\n【数据统计】\n{r3['text']}",
            "严格按定稿大纲写完整份 Markdown 工作汇报（全部章节，不缺章）。要求："
            "①所有数字只能来自给定统计，不得估算或编造；②问题与计划章节基于未完成项、完成度等已知事实撰写，"
            "数据无法支撑的指标（延期、工时、日期等）明确写“现有数据无法判定，需补充××数据”，"
            "严禁出现“待补充/TODO/XXX/略”等占位符或省略；③使用规范 Markdown 表格，标题层级不跳级。",
            corr, in_reply_to=m4.msg_id, mock_key="writer_draft",
        )
        draft = r5["text"]
        self.final_draft = draft

        # 6. Writer -> Checker（初审）
        m6, r6 = self.handoff(
            "checker_review", "writer", "checker", "DRAFT_HANDOFF", "初稿提交审核",
            f"【定稿大纲】\n{r4['text']}\n\n【待审初稿】\n{draft}",
            "按四项清单审核：①章节完整性（对照大纲逐章核对）②数据一致性（对照给定统计，"
            "注意“进行中 2 项、未开始 1 项”是两个不同状态，不得合并或改错）③Markdown 格式"
            "（标题/表格/占位符，出现“待补充/TODO/XXX”即判不合格）④可读性。"
            "第一行必须是“审核结果：通过”或“审核结果：需修改”，随后给出具体意见。",
            corr, in_reply_to=m5.msg_id, mock_key="checker_pass",
        )
        verdict = parse_verdict(r6["text"])
        self.verdict = verdict
        review = r6["text"]
        last_checker_msg = m6

        # 7. 最多一轮修订循环；复审失败不中断，降级为“以初审意见+修订稿交付”
        if verdict in ("reject", "unknown"):
            self.revision_count = 1
            self.bus.event("REVISION_LOOP", round=1, verdict=verdict)
            m7, r7 = self.handoff(
                "writer_revise", "checker", "writer", "REVIEW_RESULT", "审核意见（第1轮）：请修订",
                f"【审核意见】\n{review}\n\n【原稿】\n{draft}",
                "根据审核意见修订稿件，输出完整修订稿：补齐缺失章节、清除全部“待补充/TODO”占位符"
                "（数据不足处改为“现有数据无法判定，需补充××”的明确说明），只改审核指出的问题，"
                "不要改动已合格的数字与表格。",
                corr, in_reply_to=m6.msg_id, mock_key="writer_revision",
            )
            draft = r7["text"]
            self.final_draft = draft
            try:
                m8, r8 = self.handoff(
                    "checker_recheck", "writer", "checker", "DRAFT_HANDOFF", "修订稿提交复审（第1轮）",
                    f"【修订稿】\n{draft}",
                    "重新按四项清单审核，第一行给出“审核结果：通过”或“审核结果：需修改”。",
                    corr, in_reply_to=m7.msg_id, mock_key="checker_pass",
                )
                verdict = parse_verdict(r8["text"])
                self.verdict = verdict
                review = r8["text"]
                last_checker_msg = m8
            except AgentRunError as exc:
                self.bus.event("RECHECK_FAILED", error=str(exc)[:600])
                verdict = "recheck-failed"
                self.verdict = verdict
                review = (
                    f"（复审调用失败，已保留初审意见与 Writer 修订稿。错误摘要：{str(exc)[:300]}）\n\n"
                    f"【初审意见】\n{review}"
                )

        # 8. Checker -> Manager（终审结论）；汇总失败时用稿件兜底，保证日志完整
        stats_note = (
            f"【协作统计（必须如实引用，不得虚构）】本次共 {len(self.steps) + 1} 次 Agent 交接"
            f"（含本次汇总），Writer 修订轮次为 {self.revision_count}，终审结论为 {verdict}。"
        )
        try:
            m9, r9 = self.handoff(
                "manager_final", "checker", "manager", "REVIEW_RESULT", "终审结论与成稿，请汇总交付",
                f"{stats_note}\n\n【终审结论】\n{review}\n\n【最终成稿】\n{draft}",
                "汇总本次协作过程（经过哪些 Agent、修订了几轮——严格按上方统计填写，"
                "没有修订就写“一次审核通过、无需修订”），向用户输出最终交付说明，并附上最终成稿。",
                corr, in_reply_to=last_checker_msg.msg_id, mock_key="manager_final",
            )
            final_report = r9["text"]
        except AgentRunError as exc:
            self.bus.event("MANAGER_FINAL_FAILED", error=str(exc)[:600])
            final_report = (
                f"（Manager 汇总调用失败：{str(exc)[:300]}。以下为 Writer 最终稿件。）\n\n{draft}"
            )

        self.bus.event(
            "WORKFLOW_END",
            verdict=verdict,
            revisions=self.revision_count,
            steps=len(self.steps),
        )

        # 产物落盘
        (self.bus.run_dir / "writer-draft.md").write_text(draft, encoding="utf-8")
        (self.bus.run_dir / "final-report.md").write_text(final_report, encoding="utf-8")

        summary = {
            "run_id": corr,
            "finished_at": now_iso(),
            "mode": "mock" if self.mock else "real",
            "verdict": verdict,
            "revisions": self.revision_count,
            "steps": self.steps,
            "final_report": final_report,
        }
        (self.bus.run_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return summary
