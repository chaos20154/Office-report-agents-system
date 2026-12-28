# -*- coding: utf-8 -*-
"""
实验三/四入口：运行多 Agent 协作流程。

用法（仓库根目录）：
    # 离线演练（不调用模型，验证链路与工具）
    python -m orchestrator --mock

    # 实验四测试场景 1：技术部 Q2（进度+考勤+成果，导出 PDF）
    python -m orchestrator --scenario tech-q2

    # 实验四测试场景 2：行政部 Q1（满意度）
    python -m orchestrator --scenario admin-q1

    # 自定义需求（自动解析部门/周期/数据域/PDF）
    python -m orchestrator --task "生成2026年第二季度技术部工作汇报，包含项目进度、人员考勤、成果统计，格式为Markdown，导出为PDF"

    # 不启动本地 HTTP 数据接口（直接读文件）
    python -m orchestrator --scenario tech-q2 --no-api
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

# Windows 控制台默认 GBK，统一为 UTF-8，避免进度面板中的中文/符号报错
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

from .bus import MessageBus, now_iso  # noqa: E402
from .data_client import DataProvider  # noqa: E402
from .progress import ProgressPrinter  # noqa: E402
from .report import write_reports  # noqa: E402
from .requirement import parse_requirement  # noqa: E402
from .workflow import CollaborationWorkflow  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_ROOT = REPO_ROOT / "tests" / "data"
DEFAULT_OUTPUT = REPO_ROOT / "outputs"

SCENARIO_TASKS = {
    "tech-q2": (
        "生成2026年第二季度技术部工作汇报，包含项目进度、人员考勤、成果统计，"
        "格式为Markdown，导出为PDF"
    ),
    "admin-q1": (
        "生成2026年第一季度行政部工作汇报，重点突出行政服务满意度，格式为Markdown"
    ),
}


def wait_api_health(base_url: str, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except OSError:
            time.sleep(0.5)
    return False


def start_mock_api(data_dir: Path, port: int) -> subprocess.Popen | None:
    script = REPO_ROOT / "tools" / "mock_enterprise_api.py"
    proc = subprocess.Popen(
        [sys.executable, str(script), "--data-dir", str(data_dir), "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        cwd=str(REPO_ROOT),
    )
    base_url = f"http://127.0.0.1:{port}"
    if wait_api_health(base_url):
        print(f"[system] 模拟企业数据接口已启动：{base_url}（数据目录 {data_dir.name}）")
        return proc
    proc.terminate()
    print("[system] 模拟数据接口启动失败，将回退为直接读取本地文件。")
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenClaw 多 Agent 协作编排器（实验三/四）")
    parser.add_argument("--task", default=None, help="用户任务描述（默认按场景生成）")
    parser.add_argument("--scenario", choices=list(SCENARIO_TASKS.keys()), default=None,
                        help="内置测试场景：tech-q2 / admin-q1")
    parser.add_argument("--data-dir", default=None, help="数据目录（默认 tests/data/<scenario>）")
    parser.add_argument("--output-root", default=str(REPO_ROOT / "runs"), help="运行产物根目录")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="最终报告/PDF 输出目录")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--api-port", type=int, default=8765)
    parser.add_argument("--no-api", action="store_true", help="不启动 HTTP 数据接口，直接读文件")
    parser.add_argument("--model-override", default="deepseek/deepseek-flash")
    parser.add_argument("--fallback-model", default="deepseek/deepseek-v4-pro")
    parser.add_argument("--thinking", default="off")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--mock-reject-once", action="store_true")
    args = parser.parse_args(argv)

    scenario = args.scenario
    task = args.task or (SCENARIO_TASKS[scenario] if scenario else SCENARIO_TASKS["tech-q2"])

    # 1) 需求解析
    spec = parse_requirement(task, scenario_hint=scenario or "")
    if not spec.scenario_hint:
        spec.scenario_hint = "tech-q2"
    scenario_dir = Path(args.data_dir) if args.data_dir else DATA_ROOT / spec.scenario_hint
    if not scenario_dir.is_dir():
        print(f"[ERROR] 数据目录不存在：{scenario_dir}", file=sys.stderr)
        return 2

    print("=== 需求解析结果 ===")
    print(spec.to_markdown())
    print(f"数据目录：{scenario_dir}")

    run_id = args.run_id or f"run-{now_iso()[:19].replace(':', '').replace('-', '')}"
    run_dir = Path(args.output_root) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    bus = MessageBus(run_dir, run_id)
    bus.subscribe(ProgressPrinter().handle)
    bus.event("REQUIREMENT_PARSED", spec=spec.to_dict())

    # 2) 数据接口（真实模式自动启动；mock 模式直接读文件）
    api_proc = None
    api_base = None
    if not args.no_api and not args.mock:
        api_proc = start_mock_api(scenario_dir, args.api_port)
        if api_proc:
            api_base = f"http://127.0.0.1:{args.api_port}"

    def tool_callback(event: dict) -> None:
        # data_client 回调自带 "event" 字段（TOOL_CALL/TOOL_RESULT/...），
        # 转发为总线事件时改名为 tool_event，避免覆盖总线事件类型
        payload = {k: v for k, v in event.items() if k != "event"}
        bus.event("TOOL_CALLBACK", tool_event=event.get("event"), **payload)

    provider = DataProvider(scenario_dir, api_base=api_base, tool_callback=tool_callback)

    # 3) 协作流程
    # mock 演练产物隔离到 runs/<run-id>/outputs，避免覆盖 outputs/ 下的真实交付物
    output_root = Path(args.output_dir)
    if args.mock:
        output_root = run_dir / "outputs"

    workflow = CollaborationWorkflow(
        bus=bus, spec=spec, provider=provider, timeout=args.timeout,
        mock=args.mock, mock_reject_once=args.mock_reject_once,
        model_override=(args.model_override or None),
        fallback_model=(args.fallback_model or None),
        thinking=(args.thinking or None),
        output_dir=output_root / spec.scenario_hint,
    )

    try:
        summary = workflow.run(task)
    except Exception as exc:  # noqa: BLE001
        bus.event("WORKFLOW_ERROR", error=str(exc))
        print(f"[FAILED] 协作流程中断：{exc}", file=sys.stderr)
        print(f"现场日志：{run_dir}", file=sys.stderr)
        return 1
    finally:
        if api_proc:
            api_proc.terminate()
            try:
                api_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                api_proc.kill()

    md_path, csv_path = write_reports(run_dir, summary)
    print("\n=== 协作完成 ===")
    print(f"审核结论：{summary['verdict']}；修订：{summary['revisions']}；交接：{len(summary['steps'])}")
    print(f"完整日志：{md_path}")
    print(f"CSV 记录：{csv_path}")
    print(f"Markdown：{summary['report_md']}")
    if summary.get("pdf"):
        print(f"PDF：{summary['pdf']}")
    print(f"审核报告：{summary['audit_report']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
