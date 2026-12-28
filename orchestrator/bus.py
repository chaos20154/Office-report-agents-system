# -*- coding: utf-8 -*-
"""
消息总线（Message Bus）——实验三多 Agent 通信层

职责：
1. 以 JSONL 追加写的方式持久化所有 Agent 间消息（messages.jsonl），保证可审计、可回放；
2. 为每个接收方维护 inbox/ 目录（一封消息一个 JSON 文件），模拟"邮箱投递"；
3. 为每个发送方维护 outbox/ 目录（Agent 的回复正文 Markdown）；
4. 记录通信事件流 events.jsonl（发送、接收、Agent 开始/结束、审核驳回等）。

设计说明：
OpenClaw 的每次 `openclaw agent` 调用都是一个独立会话，Agent 之间不共享内存，
因此所有上下文都通过"消息信封"显式传递。本模块就是这套显式消息传递的落地实现。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now_iso() -> str:
    """返回带本地时区的 ISO8601 时间戳，例如 2026-12-27T19:05:31+08:00。"""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class Message:
    """Agent 间通信的统一消息信封。"""

    msg_id: str                 # 消息编号，如 M-001
    run_id: str                 # 协作运行编号（一次端到端流程共享）
    timestamp: str              # 发送时间
    sender: str                 # 发送方 Agent id（user 表示用户输入）
    receiver: str               # 接收方 Agent id
    msg_type: str               # 消息类型，见 docs/communication-protocol.md
    subject: str                # 主题（一句话说明）
    correlation_id: str         # 关联编号：同一次协作的所有消息共用，便于串链
    payload: str                # 消息正文（Markdown 文本）
    in_reply_to: str | None = None   # 回复的原消息编号
    artifacts: list[str] = field(default_factory=list)  # 附带产物路径（如生成的文件）
    status: str = "sent"        # sent -> delivered -> replied


class MessageBus:
    """文件型消息总线：JSONL 台账 + inbox/outbox 目录。"""

    def __init__(self, run_dir: Path, run_id: str):
        self.run_dir = Path(run_dir)
        self.run_id = run_id
        self.inbox_root = self.run_dir / "inbox"
        self.outbox_root = self.run_dir / "outbox"
        self.prompt_root = self.run_dir / "prompts"
        self.raw_root = self.run_dir / "raw"
        for directory in (self.inbox_root, self.outbox_root, self.prompt_root, self.raw_root):
            directory.mkdir(parents=True, exist_ok=True)

        self.messages_path = self.run_dir / "messages.jsonl"
        self.events_path = self.run_dir / "events.jsonl"

        # 事件监听器（如实时中文进度面板）；监听器异常不得影响主流程
        self._listeners: list = []

        # 断点续跑：若台账已存在，从现有消息数继续编号
        self._seq = 0
        if self.messages_path.exists():
            with self.messages_path.open("r", encoding="utf-8") as fh:
                self._seq = sum(1 for line in fh if line.strip())

    def subscribe(self, listener) -> None:
        """注册事件监听器：listener(event_dict)，每个事件落盘后同步调用。"""
        self._listeners.append(listener)

    # ---------- 底层写入 ----------

    @staticmethod
    def _append_jsonl(path: Path, obj: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, ensure_ascii=False) + "\n")

    def event(self, event_type: str, **detail: Any) -> dict[str, Any]:
        """记录一条通信/流程事件到 events.jsonl，并通知订阅者。"""
        event = {"ts": now_iso(), "event": event_type, "run_id": self.run_id, **detail}
        self._append_jsonl(self.events_path, event)
        for listener in list(self._listeners):
            try:
                listener(event)
            except Exception:  # noqa: BLE001 进度展示失败不能影响协作主流程
                pass
        return event

    # ---------- 消息收发 ----------

    def send(
        self,
        sender: str,
        receiver: str,
        msg_type: str,
        subject: str,
        payload: str,
        correlation_id: str,
        in_reply_to: str | None = None,
        artifacts: list[str] | None = None,
    ) -> Message:
        """发送一条消息：写台账 + 投递到接收方 inbox + 记录 SENT 事件。"""
        self._seq += 1
        msg = Message(
            msg_id=f"M-{self._seq:03d}",
            run_id=self.run_id,
            timestamp=now_iso(),
            sender=sender,
            receiver=receiver,
            msg_type=msg_type,
            subject=subject,
            correlation_id=correlation_id,
            payload=payload,
            in_reply_to=in_reply_to,
            artifacts=artifacts or [],
        )
        self._append_jsonl(self.messages_path, asdict(msg))

        inbox_dir = self.inbox_root / receiver
        inbox_dir.mkdir(parents=True, exist_ok=True)
        (inbox_dir / f"{msg.msg_id}.json").write_text(
            json.dumps(asdict(msg), ensure_ascii=False, indent=2), encoding="utf-8"
        )

        self.event(
            "MESSAGE_SENT",
            msg_id=msg.msg_id,
            sender=sender,
            receiver=receiver,
            msg_type=msg_type,
            subject=subject,
            in_reply_to=in_reply_to,
            chars=len(payload),
        )
        return msg

    def receive(self, msg: Message) -> None:
        """接收方取信：标记 delivered 并记录 RECEIVED 事件。"""
        msg.status = "delivered"
        self.event(
            "MESSAGE_RECEIVED",
            msg_id=msg.msg_id,
            sender=msg.sender,
            receiver=msg.receiver,
            msg_type=msg.msg_type,
        )

    def complete(self, incoming: Message, reply_text: str, meta: dict[str, Any] | None = None) -> None:
        """Agent 处理完成：回复正文存入【回复方】outbox，记录 REPLY 事件。"""
        incoming.status = "replied"
        outbox_dir = self.outbox_root / incoming.receiver
        outbox_dir.mkdir(parents=True, exist_ok=True)
        (outbox_dir / f"{incoming.msg_id}-reply.md").write_text(reply_text, encoding="utf-8")

        self.event(
            "AGENT_REPLY",
            msg_id=incoming.msg_id,
            sender=incoming.receiver,
            receiver=incoming.sender,
            reply_chars=len(reply_text),
            **(meta or {}),
        )

    # ---------- 提示词与原始响应落盘 ----------

    def save_prompt(self, step: str, content: str) -> Path:
        path = self.prompt_root / f"{step}.txt"
        path.write_text(content, encoding="utf-8")
        return path

    def save_raw(self, step: str, raw: str) -> Path:
        path = self.raw_root / f"{step}.json"
        path.write_text(raw, encoding="utf-8")
        return path
