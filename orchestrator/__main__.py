# -*- coding: utf-8 -*-
"""
实验三入口：运行多 Agent 协作流程。

用法（在仓库根目录）：
    # 1) 离线演练：不调用模型，用内置回复验证通信链路与日志生成
    python -m orchestrator --mock

    # 2) 真实运行：调用本机 OpenClaw 的 5 个 Agent（需要 DeepSeek 余额）
    python -m orchestrator

    # 3) 演练“审核驳回 -> Writer 修订 -> 复审通过”的循环
    python -m orchestrator --mock --mock-reject-once

输出：runs/<run-id>/ 下的 messages.jsonl、events.jsonl、inbox/、outbox/、
      collaboration-log.md / .csv、summary.json、final-report.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .bus import MessageBus, now_iso
from .report import write_reports
from .workflow import CollaborationWorkflow

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_FILE = REPO_ROOT / "tests" / "data" / "project-progress.csv"
DEFAULT_TASK = (
    "请基于 tests/data/project-progress.csv 生成本季度工作汇报，"
    "按“任务拆解 → 大纲 → 数据统计 → 撰稿 → 审核 → 汇总”的协作流程完成。"
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenClaw 多 Agent 协作编排器（实验三）")
    parser.add_argument("--task", default=DEFAULT_TASK, help="用户任务描述")
    parser.add_argument("--data-file", default=str(DEFAULT_DATA_FILE), help="DataAgent 读取的 CSV")
    parser.add_argument("--output-root", default=str(REPO_ROOT / "runs"), help="运行产物根目录")
    parser.add_argument("--run-id", default=None, help="自定义运行编号（默认按时间生成）")
    parser.add_argument("--timeout", type=int, default=300, help="单个 Agent 调用超时秒数")
    parser.add_argument(
        "--model-override",
        default="deepseek/deepseek-flash",
        help="覆盖所有 Agent 的模型（默认 flash，速度快；传空字符串则使用各 Agent 配置）",
    )
    parser.add_argument(
        "--thinking",
        default="off",
        help="思考等级（默认 off；可选 off/minimal/low/medium/high 等）",
    )
    parser.add_argument("--mock", action="store_true", help="离线模拟模式，不调用真实模型")
    parser.add_argument("--mock-reject-once", action="store_true", help="模拟 Checker 首轮驳回一次")
    args = parser.parse_args(argv)

    run_id = args.run_id or f"run-{now_iso()[:19].replace(':', '').replace('-', '')}"
    run_dir = Path(args.output_root) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    data_file = Path(args.data_file)
    if not data_file.exists():
        print(f"[ERROR] 数据文件不存在：{data_file}", file=sys.stderr)
        return 2

    print(f"=== 多 Agent 协作开始：{run_id}（{'MOCK' if args.mock else 'REAL'}）===")
    bus = MessageBus(run_dir, run_id)
    workflow = CollaborationWorkflow(
        bus=bus,
        data_file=data_file,
        timeout=args.timeout,
        mock=args.mock,
        mock_reject_once=args.mock_reject_once,
        model_override=(args.model_override or None),
        thinking=(args.thinking or None),
    )

    try:
        summary = workflow.run(args.task)
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，把失败也落盘
        bus.event("WORKFLOW_ERROR", error=str(exc))
        print(f"[FAILED] 协作流程中断：{exc}", file=sys.stderr)
        print(f"现场日志：{run_dir}", file=sys.stderr)
        return 1

    md_path, csv_path = write_reports(run_dir, summary)

    print("=== 协作完成 ===")
    print(f"审核结论：{summary['verdict']}；修订轮次：{summary['revisions']}；交接次数：{len(summary['steps'])}")
    print(f"完整日志：{md_path}")
    print(f"CSV 记录：{csv_path}")
    print(f"最终成稿：{run_dir / 'final-report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
