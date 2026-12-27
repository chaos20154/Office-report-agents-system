# -*- coding: utf-8 -*-
"""
test-data-tools.py — 实验四数据层自测（无需大模型、无需联网）。

覆盖：
1. csv / txt / docx 三种格式读取；
2. 脏数据校验（越界、枚举、重复主键、缺失值）；
3. 统计汇总；
4. 本地模拟 HTTP 数据接口（进程内启动 ThreadingHTTPServer）。

运行：python tests/test-data-tools.py
退出码 0=全部通过，1=存在失败。
"""
from __future__ import annotations

import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from orchestrator.data_client import (  # noqa: E402
    DataProvider,
    EnterpriseAPIClient,
    read_tabular,
    summarize,
    validate_dataset,
)
from tools.mock_enterprise_api import make_handler  # noqa: E402

PASS, FAIL = 0, 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def main() -> int:
    print("== 1. 多格式读取 ==")
    csv_headers, csv_rows = read_tabular(REPO / "tests/data/tech-q2/projects.csv")
    check("CSV 读取 5 行", len(csv_rows) == 5, f"实际 {len(csv_rows)}")
    check("CSV 表头含完成度", "完成度" in csv_headers)

    txt_path = REPO / "tests/data/formats/sample.txt"
    txt_path.write_text("姓名\t分数\n张三\t90\n李四\t85\n", encoding="utf-8")
    txt_headers, txt_rows = read_tabular(txt_path)
    check("TXT 制表符分隔读取", len(txt_rows) == 2 and txt_headers == ["姓名", "分数"], str(txt_headers))

    docx_path = REPO / "tests/data/formats/sample-table.docx"
    if docx_path.exists():
        d_headers, d_rows = read_tabular(docx_path)
        check("DOCX 表格读取 2 行", len(d_rows) == 2 and "事项" in d_headers, f"{d_headers} {len(d_rows)}")
    else:
        check("DOCX 样例存在（先运行 tools/make_sample_docx.py）", False)

    print("== 2. 数据校验（脏数据）==")
    dirty_h, dirty_r = read_tabular(REPO / "tests/data/formats/dirty-projects.csv")
    issues = validate_dataset("projects", dirty_h, dirty_r)
    messages = " | ".join(i["message"] for i in issues)
    check("检出完成度越界 130", "130" in messages)
    check("检出非法状态枚举", "未知状态" in messages)
    check("检出主键重复", "重复" in messages)
    check("检出缺失值", "为空" in messages)
    check("错误级别问题≥2（越界+重复主键）", sum(i["level"] == "error" for i in issues) >= 2, str(issues))
    check("警告级别问题≥2（缺失+非法枚举）", sum(i["level"] == "warning" for i in issues) >= 2, str(issues))

    print("== 3. 统计汇总 ==")
    h, rows = read_tabular(REPO / "tests/data/tech-q2/attendance.csv")
    stats = summarize("attendance", h, rows)
    check("考勤总工时/加班合计=48", stats["overtime_hours_total"] == 48, str(stats))
    check("考勤平均出勤=20.8", stats["attendance_days_avg"] == 20.8, str(stats))

    h, rows = read_tabular(REPO / "tests/data/admin-q1/satisfaction.csv")
    stats = summarize("satisfaction", h, rows)
    check("满意度均分=4.38", stats["score_avg"] == 4.38, str(stats))
    check("投诉总数=35", stats["complaint_total"] == 35, str(stats))
    check("排名第一为食堂/保洁之外最高", stats["ranked_services"][0]["service"] == "门禁与安保",
          str(stats["ranked_services"][0]))

    print("== 4. 本地 HTTP 数据接口 ==")
    data_dir = REPO / "tests/data/tech-q2"
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(data_dir))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = EnterpriseAPIClient(f"http://127.0.0.1:{port}")
        check("健康检查", client.health())
        payload = client.fetch_domain("achievements")
        check("HTTP 获取成果数据 4 条", payload["count"] == 4, str(payload.get("count")))

        provider = DataProvider(data_dir, api_base=f"http://127.0.0.1:{port}")
        bundle = provider.load_domain("projects")
        check("DataProvider 优先走 HTTP", bundle["source"].startswith("mock-enterprise-api"), bundle["source"])
        check("Provider 校验无错误", not any(i["level"] == "error" for i in bundle["issues"]),
              str(bundle["issues"]))

        # 接口不可用时回退本地文件
        provider_fallback = DataProvider(data_dir, api_base="http://127.0.0.1:59999")
        bundle2 = provider_fallback.load_domain("projects")
        check("接口失败回退本地 CSV", bundle2["source"].startswith("local-file"), bundle2["source"])
    finally:
        server.shutdown()

    print(f"\n结果：{PASS} 通过，{FAIL} 失败")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
