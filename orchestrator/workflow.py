# -*- coding: utf-8 -*-
"""
多 Agent 协作工作流 v2（实验四）。

在实验三固定链路基础上增加：
1. 需求解析：RequirementSpec 驱动数据域、章节、输出格式与 PDF 导出；
2. 工具调用：编排器作为工具运行时，执行 data_client（HTTP 接口/本地文件/校验）、
   md_fix（格式自动修正）、md_lint（机器检查）、md_export（HTML/PDF）；
3. 异常处理：瞬时错误重试（runner 内）+ 备用模型切换 + 单步失败降级兜底，流程不中断；
4. 详细审核报告：机器检查结果与 Checker 语义审核合并落盘。

链路：
  user → Manager（需求确认+拆解）
       → Planner（按数据域出大纲）
       → DataAgent（工具取数/校验/统计）
       → Planner（定稿大纲）
       → Writer（完整报告）
       → [md_fix + md_lint] → Checker（详细审核；驳回则 Writer 修订一轮）
       → Manager（汇总交付）→ [PDF 导出]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .bus import MessageBus, now_iso
from .data_client import DataProvider, format_bundle_for_prompt
from .openclaw_runner import AgentRunError, run_agent
from .requirement import DOMAIN_LABELS, RequirementSpec

ROLE_NAMES = {
    "manager": "项目经理 ManagerAgent",
    "planner": "规划师 PlannerAgent",
    "data-agent": "数据工程师 DataAgent",
    "writer": "撰稿人 WriterAgent",
    "checker": "审核员 CheckerAgent",
    "user": "用户",
}

REPO_ROOT = Path(__file__).resolve().parent.parent
MD_FIX = REPO_ROOT / "agents/checker/skills/md-lint/md_fix.py"
MD_LINT = REPO_ROOT / "agents/checker/skills/md-lint/md_lint.py"
MD_EXPORT = REPO_ROOT / "agents/writer/skills/md-to-pdf/md_export.py"

MAX_PAYLOAD_CHARS = 12000

LENGTH_HINTS = {
    "manager_intake": "不超过 600 字，分派表格不超过 8 行",
    "planner_outline": "不超过 700 字，按需求数据域列出章节与每章要点",
    "data_request": "不超过 500 字，只给统计结论、校验结果与必要表格",
    "planner_final": "不超过 800 字，给出可直接撰稿的章节大纲",
    "writer_draft": "不超过 1800 字，按大纲写完整报告；严禁“待补充/TODO/XXX”占位符",
    "checker_review": "不超过 600 字；第一行必须是审核结论，随后按清单给出具体意见",
    "writer_revise": "不超过 1800 字，输出完整修订稿，清除全部占位符",
    "checker_recheck": "不超过 600 字；第一行必须是审核结论",
    "manager_final": "不超过 600 字，先如实说明协作过程，再给出最终成稿",
}

MOCK = {
    "manager_intake": "## 任务拆解\n已解析需求，将按“大纲→取数→撰稿→机器校验→审核→汇总”执行。",
    "planner_outline": "## 汇报大纲\n1. 工作概述\n2. 数据域分析\n3. 存在问题\n4. 下一步计划",
    "data_request": "（mock）数据已由数据工具加载并校验，详见消息中的统计 JSON。",
    "planner_final": "## 定稿大纲\n1. 工作概述；2. 各数据域分析；3. 存在问题；4. 下一步计划。",
    "writer_draft": "# 工作汇报\n\n## 一、工作概述\n本报告基于系统数据自动生成。\n\n## 二、数据分析\n数据统计见表格。\n\n## 三、存在问题\n数据不足项已明确标注。\n\n## 四、下一步计划\n按计划推进各项工作。\n",
    "checker_pass": "审核结果：通过\n\n1. 完整性：章节齐全。\n2. 数据一致性：数字与统计一致。\n3. 格式规范：机器检查通过，无占位符。\n4. 可读性：结构清晰。",
    "checker_reject": "审核结果：需修改\n\n1. 完整性：缺少部分章节。\n2. 格式规范：存在占位内容。\n请 Writer 修订。",
    "writer_revision": "# 工作汇报（修订稿）\n\n## 一、工作概述\n已补全。\n\n## 二、数据分析\n数据一致。\n\n## 三、存在问题\n已补充。\n\n## 四、下一步计划\n已补充。\n",
    "manager_final": "## 协作完成总结\n本次协作完成报告撰写与审核，详见附件成稿。",
}


def parse_verdict(text: str) -> str:
    """从 Checker 自由文本判定 pass/reject/unknown，避免“无需修改”误判。"""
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
        spec: RequirementSpec,
        provider: DataProvider | None = None,
        timeout: int = 300,
        mock: bool = False,
        mock_reject_once: bool = False,
        model_override: str | None = "deepseek/deepseek-flash",
        fallback_model: str | None = "deepseek/deepseek-v4-pro",
        thinking: str | None = "off",
        output_dir: Path | None = None,
    ):
        self.bus = bus
        self.spec = spec
        self.provider = provider
        self.timeout = timeout
        self.mock = mock
        self.mock_reject_once = mock_reject_once
        self.model_override = model_override
        self.fallback_model = fallback_model
        self.thinking = thinking
        self.output_dir = Path(output_dir) if output_dir else REPO_ROOT / "outputs"
        self.revision_count = 0
        self.steps: list[dict[str, Any]] = []
        self.final_draft = ""
        self.verdict = "unknown"
        self.tool_logs: list[dict[str, Any]] = []
        self.audit_parts: list[str] = []

    # ---------- 本地工具执行 ----------

    def run_local_tool(self, name: str, argv: list[str], cwd: Path | None = None) -> tuple[int, str]:
        """执行 Python 工具脚本（md_fix/md_lint/md_export），记录 TOOL_CALL 事件。"""
        self.bus.event("TOOL_CALL", tool=name, argv=argv)
        proc = subprocess.run(
            [sys.executable, *argv],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(cwd or REPO_ROOT), timeout=180,
        )
        output = (proc.stdout + proc.stderr).strip()
        self.tool_logs.append({"tool": name, "argv": argv, "exit_code": proc.returncode, "output": output})
        self.bus.event("TOOL_RESULT", tool=name, exit_code=proc.returncode, output_chars=len(output))
        return proc.returncode, output

    def apply_machine_checks(self, draft: str, work_file: Path) -> tuple[str, str, str, bool]:
        """对稿件执行 md_fix 自动修正 + md_lint 检查，返回(修正后文本, fix日志, lint日志, 是否通过)。"""
        work_file.write_text(draft, encoding="utf-8")
        fix_code, fix_log = self.run_local_tool("md_fix", [str(MD_FIX), str(work_file)])
        fixed = work_file.read_text(encoding="utf-8")
        lint_code, lint_log = self.run_local_tool("md_lint", [str(MD_LINT), str(work_file)])
        return fixed, fix_log, lint_log, lint_code == 0

    # ---------- Agent 交接 ----------

    def _build_prompt(self, msg, instruction: str, length_hint: str, allow_tools: bool) -> str:
        tool_rule = (
            "本次数据已内联在消息正文中。禁止调用 exec、read、write、sessions_history、"
            "sessions_search 等任何工具，禁止读取其他文件或历史会话，直接基于正文作答。"
            if not allow_tools
            else "如正文数据不足以完成统计，允许且仅允许使用 read 工具读取指定数据文件一次；"
                 "禁止 exec、禁止 sessions_* 会话工具、禁止读取其他文件。"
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
3. 篇幅：{length_hint}。宁可简短切题，也不要扩写成冗长报告。
4. 所有数字只能使用消息正文中出现的，不得估算、补全或编造；数据不支持的指标明确写“现有数据无法判定，需补充××数据”，严禁“待补充/TODO/XXX/略”等占位符。
"""

    def handoff(
        self, step, sender, receiver, msg_type, subject, payload, instruction,
        correlation_id, in_reply_to=None, mock_key=None, allow_tools=False, fallback_text=None,
    ) -> tuple[Any, dict[str, Any]]:
        if len(payload) > MAX_PAYLOAD_CHARS:
            payload = payload[:MAX_PAYLOAD_CHARS] + "\n\n……（上游内容过长，已截断）"

        msg = self.bus.send(sender, receiver, msg_type, subject, payload, correlation_id, in_reply_to)
        prompt = self._build_prompt(msg, instruction, LENGTH_HINTS.get(step, "简洁输出"), allow_tools)
        prompt_path = self.bus.save_prompt(f"{step}-{msg.msg_id}", prompt)
        self.bus.receive(msg)
        self.bus.event("AGENT_START", step=step, agent=receiver, msg_id=msg.msg_id)

        mock_text = None
        if self.mock:
            mock_text = MOCK.get(mock_key or step, f"[mock] {receiver} 已收到 {msg.msg_id}")
            if step == "checker_review" and self.mock_reject_once and self.revision_count == 0:
                mock_text = MOCK["checker_reject"]

        result = None
        try:
            result = run_agent(
                receiver, prompt_path, f"{self.bus.run_id}-{step}-{msg.msg_id}",
                timeout=self.timeout, mock_reply=mock_text,
                model=self.model_override, thinking=self.thinking,
            )
        except AgentRunError as primary_exc:
            # 异常处理：主模型失败后切换备用模型重试一次
            if self.fallback_model and self.fallback_model != self.model_override and not self.mock:
                self.bus.event("MODEL_FALLBACK", step=step, agent=receiver,
                               from_model=self.model_override, to_model=self.fallback_model,
                               error=str(primary_exc)[:300])
                try:
                    result = run_agent(
                        receiver, prompt_path, f"{self.bus.run_id}-{step}-{msg.msg_id}-fb",
                        timeout=self.timeout, model=self.fallback_model, thinking=self.thinking,
                    )
                except AgentRunError as fallback_exc:
                    primary_exc = fallback_exc
            if result is None:
                # 降级兜底：使用规则生成内容，保证协作流程与日志完整
                if fallback_text is not None:
                    self.bus.event("AGENT_DEGRADED", step=step, agent=receiver,
                                   error=str(primary_exc)[:300], action="使用规则兜底内容继续")
                    result = {"text": fallback_text, "model": "degraded-fallback",
                              "duration_ms": 0, "raw": "", "run_id": None}
                else:
                    raise

        if result.get("raw"):
            self.bus.save_raw(f"{step}-{msg.msg_id}", result["raw"])
        self.bus.complete(msg, result["text"], {
            "model": result["model"], "duration_ms": result["duration_ms"], "run_id": result.get("run_id")})
        self.bus.event("AGENT_END", step=step, agent=receiver, msg_id=msg.msg_id,
                       model=result["model"], duration_ms=result["duration_ms"])
        self.steps.append({"step": step, "msg_id": msg.msg_id, "from": sender, "to": receiver,
                           "type": msg_type, "subject": subject, "model": result["model"],
                           "duration_ms": result["duration_ms"], "reply_chars": len(result["text"])})
        return msg, result

    # ---------- 主流程 ----------

    def run(self, user_task: str) -> dict[str, Any]:
        corr = self.bus.run_id
        self.bus.event("WORKFLOW_START", run_id=corr, mock=self.mock, spec=self.spec.to_dict())
        domain_labels = "、".join(DOMAIN_LABELS.get(d, d) for d in self.spec.domains)

        # 1. Manager
        m1, r1 = self.handoff(
            "manager_intake", "user", "manager", "USER_TASK", "用户下达办公汇报任务",
            f"{user_task}\n\n{self.spec.to_markdown()}",
            "结合结构化需求规格，复述任务并给出分派计划（表格），说明各 Agent 产出与数据域。",
            corr, mock_key="manager_intake",
            fallback_text="（Manager 调用失败，已按需求规格生成默认计划：Planner 大纲→DataAgent 取数→Writer 撰稿→Checker 审核→Manager 汇总。）",
        )

        # 2. Planner 初稿
        m2, r2 = self.handoff(
            "planner_outline", "manager", "planner", "TASK_ASSIGN", "经理分派：按数据域出大纲",
            r1["text"],
            f"需求数据域为：{domain_labels}。输出汇报大纲，章节需覆盖这些数据域，"
            "并列出每个数据域需要 DataAgent 提供的指标。",
            corr, in_reply_to=m1.msg_id, mock_key="planner_outline",
            fallback_text=f"默认大纲：一、工作概述；二、{domain_labels}分析；三、存在问题；四、下一步计划。",
        )

        # 3. DataAgent：工具取数 + 校验 + 统计（工具由编排器执行，结果作为工具返回内联）
        bundles: dict[str, dict[str, Any]] = {}
        if self.provider and not self.mock:
            self.bus.event("TOOL_CALL", tool="data_client.load_all", domains=self.spec.domains)
            bundles = self.provider.load_all(self.spec.domains)
            self.bus.event("TOOL_RESULT", tool="data_client.load_all",
                           domains={d: {"rows": b["rows"] and len(b["rows"]), "issues": len(b["issues"])}
                                    for d, b in bundles.items()})
        elif self.provider:  # mock 模式也走本地文件，验证数据工具
            bundles = self.provider.load_all(self.spec.domains)
        data_bundle_md = format_bundle_for_prompt(bundles) if bundles else "（无数据工具，使用消息中的数据）"

        m3, r3 = self.handoff(
            "data_request", "planner", "data-agent", "DATA_REQUEST", "规划师请求数据统计与校验",
            f"{r2['text']}\n\n【数据工具返回（HTTP 接口/本地文件 + 校验 + 统计）】\n{data_bundle_md}",
            "基于工具返回的真实记录，整理为结构化统计（Markdown 表格+摘要），并报告数据校验发现的问题；"
            "只使用工具结果中的数字，不得编造。",
            corr, in_reply_to=m2.msg_id, mock_key="data_request", allow_tools=True,
            fallback_text=data_bundle_md,
        )

        # 4. Planner 定稿
        m4, r4 = self.handoff(
            "planner_final", "data-agent", "planner", "DATA_RESULT", "数据回传：定稿大纲",
            f"【数据统计】\n{r3['text']}\n\n【初稿大纲】\n{r2['text']}",
            "结合真实统计与校验结果输出定稿大纲；数据不足的章节标注“需补充数据”，不得虚构指标。",
            corr, in_reply_to=m3.msg_id, mock_key="planner_final", fallback_text=r2["text"],
        )

        # 5. Writer 初稿
        m5, r5 = self.handoff(
            "writer_draft", "planner", "writer", "OUTLINE_HANDOFF", "大纲与数据交接：撰写完整汇报",
            f"【定稿大纲】\n{r4['text']}\n\n【数据统计】\n{r3['text']}",
            "按大纲写完整份 Markdown 汇报（全部章节）。数字只能来自统计；数据无法支撑的内容写"
            "“现有数据无法判定，需补充××数据”，严禁占位符；表格规范、标题不跳级。",
            corr, in_reply_to=m4.msg_id, mock_key="writer_draft",
            fallback_text=f"# 工作汇报\n\n{r3['text']}",
        )
        draft = r5["text"]
        self.final_draft = draft

        # 6. 机器修正 + Checker 初审
        work_file = self.bus.run_dir / "draft.md"
        fixed, fix_log, lint_log, lint_ok = self.apply_machine_checks(draft, work_file)
        draft = fixed
        self.audit_parts.append(
            f"# Checker 详细审核报告（{self.bus.run_id}）\n\n## 一、机器自动修正（md_fix）\n\n```\n{fix_log}\n```\n\n"
            f"## 二、格式机器检查（md_lint）\n\n```\n{lint_log}\n```\n"
        )

        m6, r6 = self.handoff(
            "checker_review", "writer", "checker", "DRAFT_HANDOFF", "初稿提交审核（含机器检查结果）",
            f"【定稿大纲】\n{r4['text']}\n\n【机器修正日志】\n{fix_log}\n\n【机器格式检查】\n{lint_log}\n\n"
            f"【待审初稿】\n{draft}",
            "先看机器检查结果，再做语义审核：①完整性（对照大纲逐章）②数据准确性（对照统计，"
            "注意不同状态不得合并、均值/合计是否正确）③格式（标题/表格/占位符）④可读性。"
            "第一行必须是“审核结果：通过”或“审核结果：需修改”，随后给逐条意见。",
            corr, in_reply_to=m5.msg_id, mock_key="checker_pass",
            fallback_text="审核结果：通过\n（Checker 模型不可用，已通过 md_lint 机器检查，格式无阻断问题。）"
            if lint_ok else "审核结果：需修改\n（Checker 模型不可用，且 md_lint 报告格式问题，请人工复核。）",
        )
        verdict = parse_verdict(r6["text"])
        self.verdict = verdict
        review = r6["text"]
        last_checker_msg = m6
        self.audit_parts.append(f"## 三、Checker 语义审核（初审）\n\n{review}\n")

        # 7. 一轮修订循环
        if verdict in ("reject", "unknown"):
            self.revision_count = 1
            self.bus.event("REVISION_LOOP", round=1, verdict=verdict)
            m7, r7 = self.handoff(
                "writer_revise", "checker", "writer", "REVIEW_RESULT", "审核意见（第1轮）：请修订",
                f"【审核意见】\n{review}\n\n【原稿】\n{draft}",
                "按意见输出完整修订稿：补齐章节、修正数据与格式、清除占位符；不要改动已合格数字。",
                corr, in_reply_to=m6.msg_id, mock_key="writer_revision", fallback_text=draft,
            )
            draft = r7["text"]
            self.final_draft = draft
            fixed2, fix_log2, lint_log2, lint_ok2 = self.apply_machine_checks(draft, work_file)
            draft = fixed2
            try:
                m8, r8 = self.handoff(
                    "checker_recheck", "writer", "checker", "DRAFT_HANDOFF", "修订稿复审（第1轮）",
                    f"【机器检查】\n{lint_log2}\n\n【修订稿】\n{draft}",
                    "重新按四项清单审核，第一行给出“审核结果：通过”或“审核结果：需修改”。",
                    corr, in_reply_to=m7.msg_id, mock_key="checker_pass",
                    fallback_text="审核结果：通过\n（复审模型不可用，机器检查通过。）" if lint_ok2
                    else "审核结果：需修改\n（复审模型不可用，机器检查仍有问题。）",
                )
                verdict = parse_verdict(r8["text"])
                self.verdict = verdict
                review = r8["text"]
                last_checker_msg = m8
                self.audit_parts.append(
                    f"## 四、修订后机器检查\n\n```\n{fix_log2}\n{lint_log2}\n```\n\n"
                    f"## 五、Checker 语义审核（复审）\n\n{review}\n")
            except AgentRunError as exc:
                self.bus.event("RECHECK_FAILED", error=str(exc)[:500])
                review = f"复审调用失败：{str(exc)[:300]}\n\n【初审意见】\n{review}"

        # 8. Manager 汇总
        stats_note = (f"【协作统计（如实引用，不得虚构）】共 {len(self.steps) + 1} 次 Agent 交接，"
                      f"Writer 修订 {self.revision_count} 轮，终审结论 {verdict}。")
        try:
            m9, r9 = self.handoff(
                "manager_final", "checker", "manager", "REVIEW_RESULT", "终审结论与成稿，请汇总交付",
                f"{stats_note}\n\n【终审结论】\n{review}\n\n【最终成稿】\n{draft}",
                "如实说明协作过程（交接数、修订轮次严格按统计），输出最终交付说明并附上完整成稿。",
                corr, in_reply_to=last_checker_msg.msg_id, mock_key="manager_final",
                fallback_text=f"## 协作完成总结\n\n（Manager 汇总调用失败，以下为 Writer 最终稿件。）\n\n{draft}",
            )
            final_report = r9["text"]
        except AgentRunError as exc:
            self.bus.event("MANAGER_FINAL_FAILED", error=str(exc)[:500])
            final_report = f"（Manager 汇总失败：{str(exc)[:200]}）\n\n{draft}"

        # 9. 产物落盘 + PDF 导出
        self.output_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[\\/:*?\"<>|\s]+", "_", f"{self.spec.department}-{self.spec.period}-工作汇报")
        report_md = self.output_dir / f"{safe_name}.md"
        report_md.write_text(draft, encoding="utf-8")
        (self.bus.run_dir / "writer-draft.md").write_text(draft, encoding="utf-8")
        (self.bus.run_dir / "final-report.md").write_text(final_report, encoding="utf-8")
        audit_md = self.bus.run_dir / "checker-audit-report.md"
        audit_md.write_text("\n".join(self.audit_parts), encoding="utf-8")

        pdf_path = None
        if self.spec.export_pdf:
            code, log = self.run_local_tool("md_export", [str(MD_EXPORT), str(report_md), "--pdf"])
            pdf_candidate = report_md.with_suffix(".pdf")
            if code == 0 and pdf_candidate.exists():
                pdf_path = pdf_candidate
                self.bus.event("PDF_EXPORTED", path=str(pdf_path), size=pdf_path.stat().st_size)

        self.bus.event("WORKFLOW_END", verdict=verdict, revisions=self.revision_count,
                       steps=len(self.steps), pdf=str(pdf_path) if pdf_path else None)

        summary = {
            "run_id": corr, "finished_at": now_iso(), "mode": "mock" if self.mock else "real",
            "spec": self.spec.to_dict(), "verdict": verdict, "revisions": self.revision_count,
            "steps": self.steps, "tool_logs": self.tool_logs,
            "report_md": str(report_md), "pdf": str(pdf_path) if pdf_path else None,
            "audit_report": str(audit_md), "final_report": final_report,
        }
        (self.bus.run_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary
