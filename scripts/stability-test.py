#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stability-test.py — 实验五稳定性测试（浸泡测试）。

目的：反复运行完整协作工作流（离线 mock 模式，覆盖编排状态机、消息总线、
数据校验/统计、md_fix/md_lint 工具与产物落盘），排查崩溃、异常退出、
文件句柄/目录残留等稳定性问题，并生成 CSV + Markdown 报告。

说明：
- mock 模式不调用大模型 API，因此本脚本验证的是“编排与工具层”的稳定性；
  模型 API、Gateway 与网络的 30 分钟在线浸泡请按 docs/deployment.md 第 8 节执行。
- 每次迭代使用独立 run 目录；成功迭代默认清理目录（保留汇总报告），
  失败迭代保留现场以便排查（--keep-runs 可保留全部）。

用法（仓库根目录）：
    python scripts/stability-test.py --iterations 30
    python scripts/stability-test.py --minutes 30          # 连续跑满 30 分钟
    python scripts/stability-test.py --iterations 100 --scenario tech-q2 --keep-runs
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from orchestrator.bus import MessageBus  # noqa: E402
from orchestrator.data_client import DataProvider  # noqa: E402
from orchestrator.requirement import parse_requirement  # noqa: E402
from orchestrator.workflow import CollaborationWorkflow  # noqa: E402
from orchestrator.__main__ import SCENARIO_TASKS  # noqa: E402

DATA_ROOT = REPO_ROOT / "tests" / "data"
LOG_DIR = REPO_ROOT / "tests" / "logs" / "stability"
SOAK_ROOT = REPO_ROOT / "runs" / "soak"


def run_one(index: int, scenario: str, batch_dir: Path, keep_runs: bool) -> dict:
    run_id = f"soak-{index:04d}"
    run_dir = batch_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now().isoformat(timespec="seconds")
    t0 = time.time()

    row = {
        "iter": index, "started_at": started, "duration_s": "",
        "verdict": "", "revisions": "", "steps": "", "report_bytes": "",
        "status": "FAIL", "error": "",
    }
    try:
        task = SCENARIO_TASKS[scenario]
        spec = parse_requirement(task, scenario_hint=scenario)
        provider = DataProvider(DATA_ROOT / scenario, api_base=None)  # 纯本地，不占端口
        bus = MessageBus(run_dir, run_id)
        wf = CollaborationWorkflow(
            bus=bus, spec=spec, provider=provider, mock=True,
            output_dir=run_dir / "outputs",
        )
        summary = wf.run(task)
        report = Path(summary["report_md"])
        size = report.stat().st_size if report.exists() else 0
        if size < 200:
            raise RuntimeError(f"报告文件异常过小：{size} bytes")

        row.update({
            "duration_s": f"{time.time() - t0:.2f}",
            "verdict": summary.get("verdict", ""),
            "revisions": summary.get("revisions", ""),
            "steps": len(summary.get("steps", [])),
            "report_bytes": size,
            "status": "PASS",
        })
    except Exception as exc:  # noqa: BLE001 单次失败不中断浸泡
        row["duration_s"] = f"{time.time() - t0:.2f}"
        row["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    finally:
        if row["status"] == "PASS" and not keep_runs:
            # 成功迭代只保留 CSV 汇总，清理临时目录，避免磁盘膨胀
            import shutil
            shutil.rmtree(run_dir, ignore_errors=True)
    return row


def write_reports(batch_id: str, scenario: str, rows: list[dict], elapsed_min: float) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = LOG_DIR / f"soak-report-{batch_id}.csv"
    fields = ["iter", "started_at", "duration_s", "verdict", "revisions",
              "steps", "report_bytes", "status", "error"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    durations = [float(r["duration_s"]) for r in rows if r["status"] == "PASS"]
    passed = sum(1 for r in rows if r["status"] == "PASS")
    failed = len(rows) - passed
    verdicts: dict[str, int] = {}
    for r in rows:
        if r["verdict"]:
            verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    p95 = sorted(durations)[int(len(durations) * 0.95) - 1] if durations else 0

    md = [
        f"# 稳定性浸泡测试报告（{batch_id}）",
        "",
        f"- 测试时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 场景：{scenario}（离线 mock 模式，覆盖编排/总线/数据/工具层）",
        f"- 迭代次数：{len(rows)}；总耗时：{elapsed_min:.1f} 分钟",
        f"- 通过：{passed}；失败：{failed}；成功率：{passed / max(len(rows), 1) * 100:.1f}%",
        f"- 单轮耗时：平均 {statistics.mean(durations):.2f}s，"
        f"中位数 {statistics.median(durations):.2f}s，P95 {p95:.2f}s" if durations else "- 无成功迭代",
        f"- 审核结论分布：{verdicts or '无'}",
        "",
        "## 失败明细",
        "",
    ]
    fails = [r for r in rows if r["status"] == "FAIL"]
    if fails:
        for r in fails:
            md.append(f"- 第 {r['iter']} 轮（{r['started_at']}）：{r['error']}")
    else:
        md.append("无失败迭代，未发现崩溃、异常退出或产物缺失。")
    md += [
        "",
        "## 说明",
        "",
        "- 本报告由 `scripts/stability-test.py` 自动生成；每轮独立运行完整工作流，",
        "  成功轮次的临时目录默认清理，失败轮次保留在 `runs/soak/<batch>/` 供排查。",
        "- 在线模型/Gateway 层的 30 分钟浸泡步骤见 `docs/deployment.md` 第 8 节。",
        "",
    ]
    (LOG_DIR / "soak-summary.md").write_text("\n".join(md), encoding="utf-8")
    # 同时更新 latest 指针
    (LOG_DIR / "soak-report-latest.csv").write_text(csv_path.read_text(encoding="utf-8-sig"), encoding="utf-8-sig")
    print("\n".join(md))
    print(f"[report] {csv_path}")
    print(f"[report] {LOG_DIR / 'soak-summary.md'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="多 Agent 工作流稳定性浸泡测试")
    parser.add_argument("--iterations", type=int, default=30, help="固定迭代次数（默认 30）")
    parser.add_argument("--minutes", type=float, default=0, help="按时间运行的分钟数；>0 时优先于 iterations")
    parser.add_argument("--scenario", choices=list(SCENARIO_TASKS), default="admin-q1")
    parser.add_argument("--keep-runs", action="store_true", help="保留每轮运行目录")
    args = parser.parse_args()

    batch_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    batch_dir = SOAK_ROOT / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    start = time.time()
    deadline = start + args.minutes * 60 if args.minutes > 0 else None
    index = 0
    print(f"[soak] 开始：scenario={args.scenario}，"
          f"模式={'限时 ' + str(args.minutes) + ' 分钟' if deadline else str(args.iterations) + ' 次'}")

    while True:
        index += 1
        row = run_one(index, args.scenario, batch_dir, args.keep_runs)
        rows.append(row)
        print(f"  #{index:03d} {row['status']} {row['duration_s']}s "
              f"verdict={row['verdict'] or '-'} {row['error'][:80]}")
        if deadline is not None and time.time() >= deadline:
            break
        if deadline is None and index >= args.iterations:
            break

    elapsed_min = (time.time() - start) / 60
    write_reports(batch_id, args.scenario, rows, elapsed_min)
    return 1 if any(r["status"] == "FAIL" for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
