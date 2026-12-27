# -*- coding: utf-8 -*-
"""
requirement.py — ManagerAgent 的需求解析器（实验四）。

把自然语言需求解析为结构化 RequirementSpec：
- 部门（技术部/行政部/...）
- 汇报周期（2026 年第二季度 / 2026Q2 / 第一季度 ...）
- 数据域（项目进度 / 人员考勤 / 成果统计 / 行政满意度）
- 输出格式（Markdown / PDF）
- 重点关注（如“重点突出行政服务满意度”）

解析采用“规则优先、可被 LLM 复核”的混合策略：规则解析确定性强、可测试；
Manager Agent 首轮仍会基于该规格输出任务拆解，体现 LLM 规划能力。
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

# 数据域关键词 -> 标准域名（与 tests/data/<scenario>/*.csv、mock API 一致）
DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "projects": ["项目进度", "进度", "项目", "完成度", "任务"],
    "attendance": ["考勤", "出勤", "加班", "请假", "工时", "人员"],
    "achievements": ["成果统计", "成果", "获奖", "交付物", "业绩"],
    "satisfaction": ["满意度", "服务评价", "投诉", "行政服务", "评价"],
}

DOMAIN_LABELS = {
    "projects": "项目进度",
    "attendance": "人员考勤",
    "achievements": "成果统计",
    "satisfaction": "行政服务满意度",
}

DEPARTMENT_KEYWORDS = ["技术部", "研发部", "行政部", "人事部", "财务部", "市场部", "运营部", "销售部"]

QUARTER_CN = {"一": 1, "二": 2, "三": 3, "四": 4, "1": 1, "2": 2, "3": 3, "4": 4}


@dataclass
class RequirementSpec:
    raw_text: str
    department: str = "未指定部门"
    period: str = "未指定周期"
    year: int | None = None
    quarter: int | None = None
    domains: list[str] = field(default_factory=list)
    output_format: str = "markdown"   # markdown / pdf
    export_pdf: bool = False
    focus: str = ""
    scenario_hint: str = ""           # 建议的数据场景目录

    def to_dict(self) -> dict:
        return asdict(self)

    def to_markdown(self) -> str:
        lines = [
            "## 结构化需求规格（由需求解析器生成）",
            "",
            f"- 原始需求：{self.raw_text}",
            f"- 部门：{self.department}",
            f"- 汇报周期：{self.period}",
            f"- 数据域：{', '.join(DOMAIN_LABELS.get(d, d) for d in self.domains) or '未识别（默认项目进度）'}",
            f"- 输出格式：{self.output_format.upper()}",
            f"- 重点关注：{self.focus or '无'}",
            f"- 建议数据场景：{self.scenario_hint or '（按数据域自动选择）'}",
        ]
        return "\n".join(lines)


def parse_requirement(text: str, scenario_hint: str = "") -> RequirementSpec:
    spec = RequirementSpec(raw_text=text.strip(), scenario_hint=scenario_hint)

    # 1) 部门
    for dept in DEPARTMENT_KEYWORDS:
        if dept in text:
            spec.department = dept
            break

    # 2) 年份 + 季度（支持“2026年第二季度”“2026 Q2”“2026Q2”“第二季度”）
    year_match = re.search(r"(20\d{2})\s*年?", text)
    if year_match:
        spec.year = int(year_match.group(1))
    q_match = re.search(r"第\s*([一二三四1-4])\s*季度", text)
    q_alt = re.search(r"Q\s*([1-4])", text, flags=re.IGNORECASE)
    if q_match:
        spec.quarter = QUARTER_CN[q_match.group(1)]
    elif q_alt:
        spec.quarter = int(q_alt.group(1))
    if spec.quarter:
        year = spec.year or 2026
        spec.period = f"{year}年第{['一', '二', '三', '四'][spec.quarter - 1]}季度"

    # 3) 数据域（按关键词命中；满意度与考勤/成果可共存）
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            spec.domains.append(domain)
    # 行政部默认关注满意度；技术部默认项目进度
    if not spec.domains:
        if spec.department == "行政部":
            spec.domains = ["satisfaction"]
        else:
            spec.domains = ["projects"]
    elif spec.department == "行政部" and "satisfaction" not in spec.domains:
        spec.domains.append("satisfaction")

    # 4) 输出格式
    if re.search(r"pdf", text, flags=re.IGNORECASE):
        spec.export_pdf = True
        spec.output_format = "pdf"
    elif re.search(r"markdown|md", text, flags=re.IGNORECASE):
        spec.output_format = "markdown"

    # 5) 重点关注
    focus_match = re.search(r"重点(?:突出|关注|说明)?[：:]?\s*([^，。；,;]+)", text)
    if focus_match:
        spec.focus = focus_match.group(1).strip()

    # 6) 场景目录提示（显式参数优先；否则按部门映射到内置两套数据）
    if not spec.scenario_hint:
        if spec.department == "行政部":
            spec.scenario_hint = "admin-q1"
        elif spec.department == "技术部":
            spec.scenario_hint = "tech-q2"

    return spec
