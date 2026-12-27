#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mock_enterprise_api.py — 模拟企业数据系统的本地 HTTP 接口（实验四）。

不依赖任何第三方库，仅用 Python 标准库启动一个只读数据服务：
    GET /api/health              健康检查
    GET /api/domains             列出可用数据域（对应 data-dir 下的 csv 文件名）
    GET /api/<domain>            返回该数据域的 JSON 记录，如 /api/projects

数据目录约定：每个数据域一个 CSV（UTF-8 with BOM 也可），例如：
    tests/data/tech-q2/projects.csv
    tests/data/tech-q2/attendance.csv
    tests/data/tech-q2/achievements.csv
    tests/data/admin-q1/satisfaction.csv

启动：
    python tools/mock_enterprise_api.py --data-dir tests/data/tech-q2 --port 8765
"""

from __future__ import annotations

import argparse
import csv
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


def load_domain(data_dir: Path, domain: str) -> dict:
    """读取 <data_dir>/<domain>.csv 并转为 JSON 记录。"""
    csv_path = data_dir / f"{domain}.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"数据域 {domain} 不存在：{csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        records = [dict(row) for row in reader]
    return {
        "domain": domain,
        "source": "mock-enterprise-api",
        "source_file": csv_path.name,
        "count": len(records),
        "fields": reader.fieldnames or [],
        "records": records,
    }


def list_domains(data_dir: Path) -> list[str]:
    return sorted(p.stem for p in data_dir.glob("*.csv"))


def make_handler(data_dir: Path):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            path = urlparse(self.path).path.rstrip("/")
            if path == "/api/health":
                self._send_json(200, {"status": "ok", "data_dir": str(data_dir)})
                return
            if path == "/api/domains":
                self._send_json(200, {"domains": list_domains(data_dir)})
                return
            if path.startswith("/api/"):
                domain = path[len("/api/"):]
                try:
                    self._send_json(200, load_domain(data_dir, domain))
                except FileNotFoundError as exc:
                    self._send_json(404, {"error": "domain_not_found", "message": str(exc)})
                except Exception as exc:  # noqa: BLE001
                    self._send_json(500, {"error": "internal_error", "message": str(exc)})
                return
            self._send_json(404, {"error": "not_found", "hint": "try /api/health or /api/<domain>"})

        def log_message(self, fmt, *args):  # 安静模式：只打印简短访问日志
            print(f"[api] {self.address_string()} - {fmt % args}")

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="模拟企业数据系统 HTTP 接口")
    parser.add_argument("--data-dir", required=True, help="CSV 数据目录")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    data_dir = Path(args.data_dir).resolve()
    if not data_dir.is_dir():
        raise SystemExit(f"数据目录不存在：{data_dir}")

    server = ThreadingHTTPServer((args.host, args.port), make_handler(data_dir))
    print(f"Mock Enterprise API 已启动: http://{args.host}:{args.port}")
    print(f"数据目录: {data_dir}")
    print(f"可用数据域: {', '.join(list_domains(data_dir))}")
    print("按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止 API 服务...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
