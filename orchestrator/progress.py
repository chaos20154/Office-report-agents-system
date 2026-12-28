# -*- coding: utf-8 -*-
"""
progress.py — 实时中文进度面板（实验四体验优化）。

订阅 MessageBus 的事件流，把“谁把什么任务交给谁、模型调用耗时、工具执行、
审核驳回、模型切换/降级、PDF 导出”等事件翻译成控制台中文进度。

设计原则：
1. 只展示，不参与流程：任何展示异常都被吞掉，绝不影响协作；
2. 非 TTY（输出被重定向到文件）时不启动计时动画，避免日志里出现 \\r 转义；
3. 与 events.jsonl 共用同一事件源，面板内容可被日志台账完整复核。
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Any

AGENT_CN = {
    "user": "用户",
    "manager": "项目经理",
    "planner": "规划师",
    "data-agent": "数据工程师",
    "writer": "撰稿人",
    "checker": "审核员",
}

STEP_CN = {
    "manager_intake": "需求确认与任务分派",
    "planner_outline": "规划师编写初稿大纲",
    "data_request": "数据取数、校验与统计",
    "planner_final": "规划师定稿大纲",
    "writer_draft": "撰稿人撰写完整报告",
    "checker_review": "审核员初审",
    "writer_revise": "撰稿人按意见修订",
    "checker_recheck": "审核员复审",
    "manager_final": "项目经理汇总交付",
}

TOOL_CN = {
    "md_fix": "Markdown 格式自动修正",
    "md_lint": "Markdown 格式机器检查",
    "md_export": "Markdown 导出 HTML/PDF",
    "data_client.load_all": "批量加载企业数据",
}

DOMAIN_CN = {
    "projects": "项目进度",
    "attendance": "人员考勤",
    "achievements": "成果统计",
    "satisfaction": "行政满意度",
}


def _cn_agent(agent_id: str) -> str:
    return AGENT_CN.get(agent_id, agent_id)


def _cn_domain(domain: str) -> str:
    return DOMAIN_CN.get(domain, domain)


class ProgressPrinter:
    """把总线事件渲染成实时进度行。"""

    def __init__(self, stream=None, show_spinner: bool | None = None):
        self.stream = stream or sys.stdout
        self.show_spinner = sys.stdout.isatty() if show_spinner is None else show_spinner
        self._lock = threading.Lock()
        self._handoff_no = 0
        self._spinner_stop: threading.Event | None = None
        self._spinner_thread: threading.Thread | None = None
        self._spinner_line = ""

    # ---------- 输出原语 ----------

    def _print(self, line: str = "") -> None:
        with self._lock:
            # 若计时动画正在显示，先清除该行，避免与正式日志交错
            if self._spinner_stop is not None and self._spinner_stop.is_set() is False:
                self.stream.write("\r" + " " * len(self._spinner_line) + "\r")
            self.stream.write(line + "\n")
            self.stream.flush()

    def _spinner_start(self, text: str) -> None:
        if not self.show_spinner:
            return
        self._spinner_stop = threading.Event()
        start = time.time()

        def _spin() -> None:
            frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
            i = 0
            while not self._spinner_stop.wait(0.4):
                elapsed = time.time() - start
                line = f"  {frames[i % len(frames)]} {text}（已用 {elapsed:4.1f}s）"
                i += 1
                with self._lock:
                    self._spinner_line = line
                    self.stream.write("\r" + line)
                    self.stream.flush()

        self._spinner_thread = threading.Thread(target=_spin, daemon=True)
        self._spinner_thread.start()

    def _spinner_stop_now(self) -> None:
        if self._spinner_stop is None:
            return
        self._spinner_stop.set()
        if self._spinner_thread is not None:
            self._spinner_thread.join(timeout=1.0)
        with self._lock:
            self.stream.write("\r" + " " * len(self._spinner_line) + "\r")
            self.stream.flush()
        self._spinner_stop = None
        self._spinner_thread = None
        self._spinner_line = ""

    # ---------- 事件入口 ----------

    def handle(self, event: dict[str, Any]) -> None:
        try:
            etype = event.get("event")
            handler = getattr(self, f"_on_{etype.lower()}", None)
            if handler:
                handler(event)
        except Exception:  # noqa: BLE001 面板永远不能影响主流程
            pass

    # 允许直接把实例注册为总线监听器：bus.subscribe(ProgressPrinter())
    __call__ = handle

    # ---------- 具体事件 ----------

    def _on_workflow_start(self, e: dict) -> None:
        mode = "离线演练（不调用大模型）" if e.get("mock") else "真实大模型协作"
        self._print("=" * 68)
        self._print(f"  多 Agent 协作开始  运行编号：{e.get('run_id')}  模式：{mode}")
        self._print("=" * 68)

    def _on_message_sent(self, e: dict) -> None:
        self._handoff_no += 1
        sender = _cn_agent(e.get("sender", ""))
        receiver = _cn_agent(e.get("receiver", ""))
        subject = e.get("subject", "")
        self._print(f"▶ 交接 #{self._handoff_no:02d}  {sender} → {receiver}：{subject}")

    def _on_agent_start(self, e: dict) -> None:
        step = STEP_CN.get(e.get("step", ""), e.get("step", ""))
        agent = _cn_agent(e.get("agent", ""))
        self._spinner_start(f"{agent}正在{step}")

    def _on_agent_end(self, e: dict) -> None:
        self._spinner_stop_now()
        agent = _cn_agent(e.get("agent", ""))
        model = e.get("model", "unknown")
        duration = e.get("duration_ms", 0) / 1000.0
        chars = e.get("reply_chars", 0)
        self._print(f"  ✓ {agent}完成：模型 {model}，耗时 {duration:.1f}s，回复 {chars} 字")

    def _on_tool_call(self, e: dict) -> None:
        tool = e.get("tool", "")
        if tool == "data_client.load_all":
            domains = "、".join(_cn_domain(d) for d in e.get("domains", []))
            self._print(f"  [工具] 批量加载企业数据：{domains}")
            return
        cn = TOOL_CN.get(tool, tool)
        argv = e.get("argv") or []
        # 取第一个非选项参数作为目标文件（md_export 的参数顺序是 脚本 输入.md --pdf）
        target_arg = next((a for a in argv[1:] if not a.startswith("-")), "")
        target = Path(target_arg).name if target_arg else ""
        self._print(f"  [工具] {cn}：{target}")

    def _on_tool_result(self, e: dict) -> None:
        tool = e.get("tool", "")
        if tool == "data_client.load_all":
            parts = []
            for domain, info in (e.get("domains") or {}).items():
                parts.append(f"{_cn_domain(domain)} {info.get('rows', 0)} 行/{info.get('issues', 0)} 个校验问题")
            self._print("         ↳ " + "；".join(parts))
        else:
            code = e.get("exit_code")
            mark = "✓" if code == 0 else f"✗ 退出码 {code}"
            self._print(f"         ↳ 执行结束（{mark}）")

    def _on_tool_callback(self, e: dict) -> None:
        """DataProvider 的细粒度数据事件（被包装为 TOOL_CALLBACK）。"""
        nested = e.get("tool_event", "")
        domain = _cn_domain(e.get("domain", ""))
        if nested == "TOOL_CALL":
            action = e.get("action", "")
            self._print(f"         [数据接口] {domain}：{action}")
        elif nested == "TOOL_RESULT":
            source = e.get("source", "")
            count = e.get("count")
            self._print(f"         ↳ {domain} 取数成功：{count} 行（来源 {source}）")
        elif nested == "VALIDATION_DONE":
            issues = e.get("issues", 0)
            errors = e.get("errors", 0)
            if errors:
                self._print(f"         ⚠ {domain} 校验发现 {issues} 个问题，其中 error {errors} 个（已随数据回传）")
            else:
                self._print(f"         ↳ {domain} 校验完成：{issues} 个警告，无阻断性错误")
        elif nested == "TOOL_ERROR":
            self._print(f"         ⚠ {domain} 接口调用失败：{e.get('error', '')}（将尝试本地文件回退）")

    def _on_model_fallback(self, e: dict) -> None:
        self._spinner_stop_now()
        self._print(f"  ⚠ 主模型 {e.get('from_model')} 调用失败，切换备用模型 {e.get('to_model')} 重试")

    def _on_agent_degraded(self, e: dict) -> None:
        self._spinner_stop_now()
        self._print(f"  ⚠ {_cn_agent(e.get('agent', ''))} 调用失败，已用规则兜底内容继续：{e.get('error', '')[:120]}")

    def _on_revision_loop(self, e: dict) -> None:
        self._print(f"↻ 审核结论为“需修改”，进入第 {e.get('round')} 轮 Writer 修订 → Checker 复审")

    def _on_recheck_failed(self, e: dict) -> None:
        self._print(f"  ⚠ 复审调用失败，保留初审意见继续汇总：{str(e.get('error', ''))[:120]}")

    def _on_manager_final_failed(self, e: dict) -> None:
        self._print(f"  ⚠ 项目经理汇总调用失败，将直接交付 Writer 成稿：{str(e.get('error', ''))[:120]}")

    def _on_pdf_exported(self, e: dict) -> None:
        size_kb = e.get("size", 0) // 1024
        self._print(f"  [PDF] 已导出：{e.get('path')}（{size_kb} KB）")

    def _on_workflow_error(self, e: dict) -> None:
        self._spinner_stop_now()
        self._print(f"✗ 协作流程中断：{e.get('error', '')}")

    def _on_workflow_end(self, e: dict) -> None:
        verdict_cn = {"pass": "通过", "reject": "需修改", "unknown": "结论不确定"}.get(e.get("verdict"), e.get("verdict"))
        self._print("=" * 68)
        self._print(
            f"  协作结束：审核结论【{verdict_cn}】，修订 {e.get('revisions', 0)} 轮，"
            f"共 {e.get('steps', 0)} 次 Agent 交接"
        )
        if e.get("pdf"):
            self._print(f"  PDF：{e.get('pdf')}")
        self._print("=" * 68)
