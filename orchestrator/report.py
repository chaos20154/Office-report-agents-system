# -*- coding: utf-8 -*-
"""把一次协作运行的 JSONL 台账渲染成人类可读的 Markdown 日志和 CSV 表格。"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .workflow import ROLE_NAMES


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_reports(run_dir: Path, summary: dict[str, Any]) -> tuple[Path, Path]:
    messages = _read_jsonl(run_dir / "messages.jsonl")
    events = _read_jsonl(run_dir / "events.jsonl")

    # msg_id -> 回复事件（含 model/duration）
    reply_meta: dict[str, dict[str, Any]] = {}
    for ev in events:
        if ev.get("event") == "AGENT_REPLY":
            reply_meta[ev["msg_id"]] = ev

    # ---------- CSV：消息级通信记录 ----------
    csv_path = run_dir / "collaboration-log.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "序号", "时间", "消息ID", "消息类型", "发件人", "收件人", "主题",
            "回复自", "正文字数", "回复模型", "回复耗时ms", "状态",
        ])
        for msg in messages:
            meta = reply_meta.get(msg["msg_id"], {})
            writer.writerow([
                msg["msg_id"], msg["timestamp"], msg["msg_id"], msg["msg_type"],
                msg["sender"], msg["receiver"], msg["subject"],
                msg.get("in_reply_to") or "", len(msg["payload"]),
                meta.get("model", ""), meta.get("duration_ms", ""),
                "replied" if msg["msg_id"] in reply_meta else msg["status"],
            ])

    # ---------- Markdown：完整协作流程日志 ----------
    md_path = run_dir / "collaboration-log.md"
    lines: list[str] = []
    lines.append(f"# 多 Agent 协作流程日志（{summary['run_id']}）")
    lines.append("")
    lines.append("## 一、运行信息")
    lines.append("")
    lines.append("| 项目 | 内容 |")
    lines.append("|---|---|")
    lines.append(f"| 运行编号 | {summary['run_id']} |")
    lines.append(f"| 运行模式 | {'离线模拟 mock' if summary['mode'] == 'mock' else '真实 OpenClaw 模型调用'} |")
    lines.append(f"| 结束时间 | {summary['finished_at']} |")
    lines.append(f"| 消息总数 | {len(messages)} |")
    lines.append(f"| 审核结论 | {summary['verdict']} |")
    lines.append(f"| 修订轮次 | {summary['revisions']} |")
    lines.append("")

    lines.append("## 二、协作步骤总览")
    lines.append("")
    lines.append("| 步骤 | 消息 | 从 → 到 | 类型 | 模型 | 耗时(s) | 回复字数 |")
    lines.append("|---|---|---|---|---|---:|---:|")
    for s in summary["steps"]:
        lines.append(
            f"| {s['step']} | {s['msg_id']} | {s['from']} → {s['to']} | {s['type']} | "
            f"{s['model']} | {s['duration_ms'] / 1000:.1f} | {s['reply_chars']} |"
        )
    lines.append("")

    lines.append("## 三、消息发送 / 接收完整记录")
    lines.append("")
    for idx, msg in enumerate(messages, start=1):
        meta = reply_meta.get(msg["msg_id"], {})
        lines.append(f"### {idx}. {msg['msg_id']} `{msg['msg_type']}`："
                     f"{ROLE_NAMES.get(msg['sender'], msg['sender'])} → "
                     f"{ROLE_NAMES.get(msg['receiver'], msg['receiver'])}")
        lines.append("")
        lines.append(f"- 时间：{msg['timestamp']}")
        lines.append(f"- 主题：{msg['subject']}")
        if msg.get("in_reply_to"):
            lines.append(f"- 回复自：{msg['in_reply_to']}")
        if meta:
            lines.append(
                f"- 接收方处理：模型 `{meta.get('model', '?')}`，"
                f"耗时 {meta.get('duration_ms', 0) / 1000:.1f}s"
            )
        lines.append("")
        lines.append("**📨 发送内容：**")
        lines.append("")
        lines.append("~~~markdown")
        lines.append(msg["payload"])
        lines.append("~~~")
        lines.append("")

        reply_file = run_dir / "outbox" / msg["receiver"] / f"{msg['msg_id']}-reply.md"
        if reply_file.exists():
            lines.append(f"**📩 {msg['receiver']} 回复：**")
            lines.append("")
            lines.append("~~~markdown")
            lines.append(reply_file.read_text(encoding="utf-8"))
            lines.append("~~~")
            lines.append("")
        else:
            lines.append("> （该消息为流程最后一条，无后续回复）")
            lines.append("")

    lines.append("## 四、最终交付（Manager 汇总）")
    lines.append("")
    lines.append("~~~markdown")
    lines.append(summary.get("final_report", ""))
    lines.append("~~~")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path, csv_path
