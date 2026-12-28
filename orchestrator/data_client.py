# -*- coding: utf-8 -*-
"""
data_client.py — DataAgent 的数据工具层（实验四）。

能力：
1. 多格式读取：.csv / .txt（逗号、制表符、竖线分隔自动探测）/ .docx（标准库解析表格）；
2. 本地数据接口调用：优先 HTTP 访问 tools/mock_enterprise_api.py，失败自动回退本地文件；
3. 数据校验：缺失值、重复主键、数值越界、状态枚举、考勤逻辑（请假≤出勤）等；
4. 结构化统计：按数据域给出汇总指标，供 Writer 直接引用。

只使用 Python 标准库，便于在无 pip 环境运行。
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

# 列名 -> 合法数值范围（闭区间）
NUMERIC_RANGES = {
    "完成度": (0, 100),
    "评分": (0, 5),
    "满意度评分": (0, 5),
    "出勤天数": (0, 31),
    "加班时长": (0, 200),
    "请假天数": (0, 31),
    "评价数": (0, 1_000_000),
    "投诉数": (0, 1_000_000),
    "工时": (0, 500),
}

STATUS_ENUM = {"已完成", "进行中", "未开始", "已延期", "已取消"}


# ---------------------------------------------------------------------------
# 多格式读取
# ---------------------------------------------------------------------------

def read_tabular(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    """读取 csv/txt/docx，统一返回 (表头, 行字典列表)。"""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _read_docx(path)
    if suffix in (".csv", ".txt"):
        return _read_delimited(path)
    raise ValueError(f"暂不支持的文件格式：{suffix}（支持 .csv/.txt/.docx）")


def _read_delimited(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    text = path.read_text(encoding="utf-8-sig")
    # 自动探测分隔符：优先逗号，其次制表符、竖线
    first_line = text.splitlines()[0] if text.splitlines() else ""
    if first_line.count("\t") >= first_line.count(",") and "\t" in first_line:
        delimiter = "\t"
    elif first_line.count("|") > first_line.count(","):
        delimiter = "|"
    else:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = reader.fieldnames or []
    rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in reader]
    return [h.strip() for h in headers], rows


def _read_docx(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """用标准库解析 .docx 中的表格（word/document.xml），无表格时解析段落。"""
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")

    tables = re.findall(r"<w:tbl[ >].*?</w:tbl>", xml, flags=re.S)
    if tables:
        table_xml = tables[0]
        trs = re.findall(r"<w:tr[ >].*?</w:tr>", table_xml, flags=re.S)
        matrix: list[list[str]] = []
        for tr in trs:
            cells = re.findall(r"<w:tc[ >].*?</w:tc>", tr, flags=re.S)
            values = []
            for tc in cells:
                # 注意：<w:t> 后必须是空格属性或直接 '>'，避免误匹配 <w:tcW> 等标签
                texts = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", tc, flags=re.S)
                values.append(html.unescape("".join(texts)).strip())
            if values:
                matrix.append(values)
        if len(matrix) >= 2:
            headers = matrix[0]
            rows = [dict(zip(headers, row + [""] * (len(headers) - len(row)))) for row in matrix[1:]]
            return headers, rows

    # 无表格：按段落返回单列文本
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)
    lines = []
    for p in paras:
        texts = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, flags=re.S)
        line = html.unescape("".join(texts)).strip()
        if line:
            lines.append(line)
    return ["文本内容"], [{"文本内容": line} for line in lines]


# ---------------------------------------------------------------------------
# 数据校验
# ---------------------------------------------------------------------------

def _to_number(value: str) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(str(value).replace("%", "").strip())
    except ValueError:
        return None


def validate_dataset(domain: str, headers: list[str], rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """返回问题列表：{level: error|warning, row, field, message}。"""
    issues: list[dict[str, Any]] = []
    if not rows:
        issues.append({"level": "error", "row": 0, "field": "-", "message": "数据集为空"})
        return issues

    # 1) 缺失值
    for idx, row in enumerate(rows, start=2):  # 表头占第 1 行
        for h in headers:
            if not str(row.get(h, "")).strip():
                issues.append({"level": "warning", "row": idx, "field": h, "message": f"字段 [{h}] 为空"})

    # 2) 主键重复（默认第一列）
    pk = headers[0] if headers else None
    if pk:
        counter = Counter(str(r.get(pk, "")).strip() for r in rows)
        for key, cnt in counter.items():
            if key and cnt > 1:
                issues.append({"level": "error", "row": "-", "field": pk,
                               "message": f"主键 [{key}] 重复出现 {cnt} 次"})

    # 3) 数值范围与类型
    for idx, row in enumerate(rows, start=2):
        for h in headers:
            if h in NUMERIC_RANGES:
                num = _to_number(row.get(h, ""))
                if num is None and str(row.get(h, "")).strip():
                    issues.append({"level": "error", "row": idx, "field": h,
                                   "message": f"[{h}] 不是合法数字：{row.get(h)!r}"})
                    continue
                if num is not None:
                    low, high = NUMERIC_RANGES[h]
                    if not (low <= num <= high):
                        issues.append({"level": "error", "row": idx, "field": h,
                                       "message": f"[{h}]={num} 超出合理范围 [{low},{high}]"})

    # 4) 状态枚举
    if "状态" in headers:
        for idx, row in enumerate(rows, start=2):
            status = str(row.get("状态", "")).strip()
            if status and status not in STATUS_ENUM:
                issues.append({"level": "warning", "row": idx, "field": "状态",
                               "message": f"状态值 [{status}] 不在标准枚举 {sorted(STATUS_ENUM)}"})

    # 5) 考勤业务逻辑：请假天数 ≤ 出勤天数
    if {"出勤天数", "请假天数"}.issubset(set(headers)):
        for idx, row in enumerate(rows, start=2):
            attend = _to_number(row.get("出勤天数", ""))
            leave = _to_number(row.get("请假天数", ""))
            if attend is not None and leave is not None and leave > attend:
                issues.append({"level": "error", "row": idx, "field": "请假天数",
                               "message": f"请假 {leave} 天大于出勤 {attend} 天，逻辑矛盾"})

    # 6) 满意度：评分与评价数一致性（有评价数但评分为空已在缺失值覆盖）
    return issues


# ---------------------------------------------------------------------------
# 统计汇总
# ---------------------------------------------------------------------------

def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def summarize(domain: str, headers: list[str], rows: list[dict[str, str]]) -> dict[str, Any]:
    """按数据域生成可直接写进汇报的统计指标。"""
    stats: dict[str, Any] = {"domain": domain, "row_count": len(rows), "columns": headers}

    def col_values(name: str) -> list[float]:
        return [n for r in rows if (n := _to_number(r.get(name, ""))) is not None]

    def distribution(name: str) -> dict[str, int]:
        return dict(Counter(str(r.get(name, "")).strip() for r in rows if str(r.get(name, "")).strip()))

    if domain == "projects" or "状态" in headers and "完成度" in headers:
        status_dist = distribution("状态")
        completion = col_values("完成度")
        stats["status_distribution"] = status_dist
        stats["completed"] = status_dist.get("已完成", 0)
        stats["in_progress"] = status_dist.get("进行中", 0)
        stats["not_started"] = status_dist.get("未开始", 0)
        stats["completion_avg"] = _mean(completion)
        stats["completion_by_owner"] = {}
        if "负责人" in headers:
            for owner in sorted({r.get("负责人", "") for r in rows}):
                vals = [_to_number(r.get("完成度", "")) for r in rows if r.get("负责人") == owner]
                vals = [v for v in vals if v is not None]
                if vals:
                    stats["completion_by_owner"][owner] = _mean(vals)

    if domain == "attendance" or "出勤天数" in headers:
        stats["attendance_days_total"] = sum(col_values("出勤天数"))
        stats["attendance_days_avg"] = _mean(col_values("出勤天数"))
        stats["overtime_hours_total"] = sum(col_values("加班时长"))
        stats["leave_days_total"] = sum(col_values("请假天数"))
        stats["by_department"] = distribution("部门") if "部门" in headers else {}

    if domain == "achievements" or "成果类型" in headers:
        stats["type_distribution"] = distribution("成果类型")
        stats["by_owner"] = distribution("负责人") if "负责人" in headers else {}
        stats["total"] = len(rows)

    if domain == "satisfaction" or "满意度评分" in headers:
        scores = col_values("满意度评分")
        evals = col_values("评价数")
        complaints = col_values("投诉数")
        stats["score_avg"] = _mean(scores)
        stats["evaluation_total"] = int(sum(evals)) if evals else 0
        stats["complaint_total"] = int(sum(complaints)) if complaints else 0
        if "服务项目" in headers and scores:
            ranked = []
            for r in rows:
                s = _to_number(r.get("满意度评分", ""))
                if s is not None:
                    ranked.append({"service": r.get("服务项目", ""), "score": s,
                                   "evaluations": r.get("评价数", ""), "complaints": r.get("投诉数", "")})
            ranked.sort(key=lambda x: x["score"], reverse=True)
            stats["ranked_services"] = ranked

    return stats


# ---------------------------------------------------------------------------
# 数据接口客户端 + 统一数据提供者
# ---------------------------------------------------------------------------

class EnterpriseAPIClient:
    """调用本地模拟企业数据系统（tools/mock_enterprise_api.py）。"""

    def __init__(self, base_url: str = "http://127.0.0.1:8765", timeout: int = 5):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/api/health", timeout=self.timeout) as resp:
                return resp.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def fetch_domain(self, domain: str) -> dict[str, Any]:
        url = f"{self.base_url}/api/{domain}"
        with urllib.request.urlopen(url, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))


class DataProvider:
    """
    统一数据入口：优先 HTTP 接口（记录工具调用），失败回退本地文件；
    读取后执行校验与统计，返回供 DataAgent / Writer 使用的数据包。
    """

    def __init__(self, scenario_dir: str | Path, api_base: str | None = "http://127.0.0.1:8765",
                 tool_callback=None):
        self.scenario_dir = Path(scenario_dir)
        self.api = EnterpriseAPIClient(api_base) if api_base else None
        self.tool_callback = tool_callback  # fn(event_dict)，用于写通信/工具日志

    def _emit(self, event: str, **detail) -> None:
        if self.tool_callback:
            self.tool_callback({"tool": "data_client", "event": event, **detail})

    def load_domain(self, domain: str) -> dict[str, Any]:
        """返回 {domain, source, headers, rows, issues, stats}。"""
        local_path = self.scenario_dir / f"{domain}.csv"
        api_ok = False
        payload: dict[str, Any] | None = None

        if self.api and self.api.health():
            try:
                self._emit("TOOL_CALL", domain=domain, action=f"GET /api/{domain}", target=self.api.base_url)
                payload = self.api.fetch_domain(domain)
                api_ok = True
                self._emit("TOOL_RESULT", domain=domain, source="http-api", count=payload.get("count"))
            except Exception as exc:  # noqa: BLE001
                self._emit("TOOL_ERROR", domain=domain, error=str(exc)[:200])

        if api_ok and payload is not None:
            headers = payload.get("fields") or list(payload["records"][0].keys()) if payload.get("records") else []
            rows = payload.get("records", [])
            source = "mock-enterprise-api(HTTP)"
        else:
            self._emit("TOOL_CALL", domain=domain, action=f"read_tabular({local_path.name})", target=str(local_path))
            if not local_path.exists():
                raise FileNotFoundError(f"数据域 {domain} 既无可用接口，也无本地文件：{local_path}")
            headers, rows = read_tabular(local_path)
            source = f"local-file:{local_path.name}"
            self._emit("TOOL_RESULT", domain=domain, source=source, count=len(rows))

        issues = validate_dataset(domain, headers, rows)
        stats = summarize(domain, headers, rows)
        error_count = sum(1 for i in issues if i["level"] == "error")
        self._emit("VALIDATION_DONE", domain=domain, issues=len(issues), errors=error_count)

        return {
            "domain": domain,
            "source": source,
            "headers": headers,
            "rows": rows,
            "issues": issues,
            "stats": stats,
        }

    def load_all(self, domains: list[str]) -> dict[str, dict[str, Any]]:
        return {d: self.load_domain(d) for d in domains}


def format_bundle_for_prompt(bundles: dict[str, dict[str, Any]]) -> str:
    """把数据包渲染成可内联给 Agent 的 Markdown 文本。"""
    parts = []
    for domain, bundle in bundles.items():
        parts.append(f"### 数据域：{domain}（来源：{bundle['source']}，{len(bundle['rows'])} 行）")
        if bundle["stats"]:
            parts.append("统计指标：")
            parts.append("```json")
            parts.append(json.dumps(bundle["stats"], ensure_ascii=False, indent=2))
            parts.append("```")
        if bundle["rows"]:
            headers = bundle["headers"]
            parts.append("原始记录：")
            parts.append("| " + " | ".join(headers) + " |")
            parts.append("| " + " | ".join(["---"] * len(headers)) + " |")
            for row in bundle["rows"]:
                parts.append("| " + " | ".join(str(row.get(h, "")) for h in headers) + " |")
        if bundle["issues"]:
            parts.append("数据校验问题：")
            for issue in bundle["issues"]:
                parts.append(f"- [{issue['level']}] 第{issue['row']}行 {issue['field']}：{issue['message']}")
        else:
            parts.append("数据校验：未发现异常。")
        parts.append("")
    return "\n".join(parts)
