# -*- coding: utf-8 -*-
"""
OpenClaw CLI 调用封装。

每个 Agent 的一次"收信 -> 思考 -> 回信"对应一次：
    openclaw agent --agent <id> --message-file <prompt.txt> --json \
        --session-key <run-id-step> --timeout 300

返回统一字典：{"text": 回复正文, "model": 模型名, "duration_ms": 耗时, "raw": 原始JSON字符串}。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


class AgentRunError(RuntimeError):
    """Agent 调用失败（CLI 非零退出、JSON 解析失败、模型返回 ok=false 等）。"""


def _resolve_openclaw() -> str:
    """在 Windows 上解析 openclaw.cmd 的完整路径，避免 shell=False 找不到 .cmd。"""
    found = shutil.which("openclaw") or shutil.which("openclaw.cmd")
    if found:
        return found
    # 本机常见安装位置（npm 全局目录），找不到时给出可操作的报错
    candidate = Path(r"D:\develop\node.js\openclaw.cmd")
    if candidate.exists():
        return str(candidate)
    raise AgentRunError(
        "未找到 openclaw 命令。请确认已安装 OpenClaw，且 node 全局目录在 PATH 中；"
        "或在运行前执行 $env:Path = \"D:\\develop\\node.js;\" + $env:Path"
    )


def _ensure_node_on_path() -> None:
    """本机 Node 26 位于 D:\\develop\\node.js；若存在则前置到 PATH（OpenClaw 要求 Node>=24.16）。"""
    node_dir = Path(r"D:\develop\node.js")
    if node_dir.exists() and str(node_dir) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{node_dir}{os.pathsep}{os.environ.get('PATH', '')}"


def _extract_json_object(stdout: str) -> dict[str, Any]:
    """CLI 正常时只输出一个 JSON 对象；容忍前后混入的日志行，截取首个 '{' 到最后一个 '}'。"""
    text = stdout.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise AgentRunError(f"无法从 CLI 输出中解析 JSON：\n{text[:800]}")
        return json.loads(text[start : end + 1])


# 可重试的临时性错误标记（模型侧超时、网关抖动、限流等）
TRANSIENT_MARKERS = (
    "timed out", "timeout", "incomplete_turn", "econnreset", "econnrefused",
    "fetch failed", "socket hang up", "502", "503", "504", "rate limit", "overloaded",
)


def run_agent(
    agent_id: str,
    prompt_file: Path,
    session_key: str,
    timeout: int = 300,
    mock_reply: str | None = None,
    model: str | None = None,
    thinking: str | None = "off",
    max_attempts: int = 2,
) -> dict[str, Any]:
    """
    调用指定 Agent 完成一轮对话，瞬时失败自动重试一次。

    :param agent_id: OpenClaw 中注册的 Agent id（manager/planner/data-agent/writer/checker）
    :param prompt_file: 已写好的提示词文件（消息信封 + 本步任务）
    :param session_key: 会话键，保证同一步骤可追溯、不同步骤互不串话
    :param timeout: 单轮超时秒数（checker 使用 v4-pro，可能较慢）
    :param mock_reply: 非 None 时跳过真实调用，直接返回该文本（用于离线演练/测试）
    :param model: 模型覆盖，如 deepseek/deepseek-flash；None 用 Agent 配置
    :param thinking: 思考等级，默认 off 以缩短耗时（可选 off/minimal/low/...）
    :param max_attempts: 最大尝试次数（仅对临时性错误重试）
    """
    if mock_reply is not None:
        time.sleep(0.2)  # 模拟网络耗时，让日志时间戳有间隔
        return {"text": mock_reply, "model": "mock-offline", "duration_ms": 200, "raw": ""}

    last_exc: AgentRunError | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return _run_once(agent_id, prompt_file, session_key, timeout, model, thinking)
        except AgentRunError as exc:
            last_exc = exc
            message = str(exc).lower()
            retryable = any(marker in message for marker in TRANSIENT_MARKERS)
            if attempt >= max_attempts or not retryable:
                raise
            time.sleep(5 * attempt)
    raise last_exc  # type: ignore[misc]


def _run_once(
    agent_id: str,
    prompt_file: Path,
    session_key: str,
    timeout: int,
    model: str | None,
    thinking: str | None,
) -> dict[str, Any]:
    _ensure_node_on_path()
    cmd = [
        _resolve_openclaw(),
        "agent",
        "--agent",
        agent_id,
        "--message-file",
        str(prompt_file),
        "--json",
        "--session-key",
        session_key,
        "--timeout",
        str(timeout),
    ]
    if model:
        cmd += ["--model", model]
    if thinking:
        cmd += ["--thinking", thinking]

    started = time.time()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout + 30,
    )
    duration_ms = int((time.time() - started) * 1000)

    if proc.returncode != 0:
        raise AgentRunError(
            f"[{agent_id}] openclaw 退出码 {proc.returncode}\n"
            f"STDOUT: {proc.stdout[-1200:]}\nSTDERR: {proc.stderr[-1200:]}"
        )

    data = _extract_json_object(proc.stdout)

    # 模型侧错误（如余额不足）：顶层 ok=false，错误信息在 error.message
    if data.get("ok") is False:
        err = data.get("error") or {}
        raise AgentRunError(f"[{agent_id}] 模型调用失败：{err.get('message', data)}")

    result = data.get("result") or {}
    payloads = result.get("payloads") or []
    text = ""
    if payloads and isinstance(payloads[0], dict):
        text = payloads[0].get("text") or ""
    if not text:
        # 兼容个别版本把正文放在 result.text / result.message
        text = result.get("text") or result.get("message") or ""
    if not text:
        raise AgentRunError(f"[{agent_id}] 返回 JSON 中没有正文：{proc.stdout[:800]}")

    meta = result.get("meta") or {}
    agent_meta = meta.get("agentMeta") or {}
    used_model = agent_meta.get("model") or meta.get("model") or model or "unknown"

    return {
        "text": text.strip(),
        "model": used_model,
        "duration_ms": duration_ms,
        "raw": proc.stdout,
        "run_id": (data.get("result") or {}).get("runId") or data.get("runId"),
    }
