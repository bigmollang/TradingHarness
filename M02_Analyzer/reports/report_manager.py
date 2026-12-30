"""Central Analysis Report Repository Manager for M02_Analyzer.

Automatically generates and stores institutional-grade Markdown analysis reports
under `M02_Analyzer/reports/YYYY-MM-DD/` and maintains `reports/INDEX.md` and
`reports/index.json`.

Every report enforces the 3-section structure:
1. 개요 (수행 일시, 요청 모듈, 사용 기법, 인용 자료)
2. 결과 (상품분석보고서 표준: 투자의견, Tear Sheet 요약, 핵심 투자포인트, 리스크 요인)
3. 내용 (참조자료 요약, 판단의 근거, 사고의 흐름)
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPORTS_DIR = Path(__file__).resolve().parent
INDEX_MD_PATH = REPORTS_DIR / "INDEX.md"
INDEX_JSON_PATH = REPORTS_DIR / "index.json"


def _sanitize_slug(text: str) -> str:
    """Sanitize target/module strings into safe filename slugs."""
    cleaned = re.sub(r"[^A-Za-z0-9가-힣._-]+", "_", text.strip())
    return cleaned.strip("_")[:60] or "UNKNOWN"


def _fmt_num(val: Any, suffix: str = "", decimals: int = 2) -> str:
    if val is None or val == "":
        return "-"
    try:
        num = float(val)
        if abs(num) >= 1e12:
            return f"{num / 1e12:.2f}T{suffix}"
        if abs(num) >= 1e9:
            return f"{num / 1e9:.2f}B{suffix}"
        if abs(num) >= 1e6:
            return f"{num / 1e6:.2f}M{suffix}"
        if float(num).is_integer() and decimals == 0:
            return f"{int(num):,}{suffix}"
        return f"{num:,.{decimals}f}{suffix}"
    except (TypeError, ValueError):
        return str(val)


def save_analysis_report(
    module: str,
    target: str,
    techniques: list[str],
    sources: list[str],
    rating: str,
    bottom_line: str,
    tear_sheet: dict[str, Any],
    investment_pillars: list[str],
    risk_factors: list[str],
    reference_summary: list[str],
    rationale: list[str],
    chain_of_thought: list[str],
    raw_payload: dict[str, Any] | None = None,
) -> Path:
    """Render a complete 3-section analysis report, save it, and update the repository index."""
    now_kst = datetime.now(timezone.utc).astimezone()
    date_str = now_kst.strftime("%Y-%m-%d")
    time_str = now_kst.strftime("%H%M%S")
    iso_ts = now_kst.isoformat(timespec="seconds")

    day_dir = REPORTS_DIR / date_str
    day_dir.mkdir(parents=True, exist_ok=True)

    mod_slug = _sanitize_slug(module)
    tgt_slug = _sanitize_slug(target)
    filename = f"{mod_slug}_{tgt_slug}_{time_str}.md"
    report_path = day_dir / filename

    tear_rows = "\n".join(f"| **{k}** | {v} |" for k, v in tear_sheet.items())
    tech_md = "\n".join(f"- {t}" for t in techniques) if techniques else "- -"
    src_md = "\n".join(f"- {s}" for s in sources) if sources else "- -"
    pillars_md = "\n".join(f"- {p}" for p in investment_pillars) if investment_pillars else "- -"
    risks_md = "\n".join(f"- {r}" for r in risk_factors) if risk_factors else "- -"
    ref_md = "\n".join(f"- {r}" for r in reference_summary) if reference_summary else "- -"
    rat_md = "\n".join(f"- {r}" for r in rationale) if rationale else "- -"
    cot_md = "\n".join(f"{i}. {step}" for i, step in enumerate(chain_of_thought, 1)) if chain_of_thought else "1. -"

    raw_block = ""
    if raw_payload is not None:
        raw_json = json.dumps(raw_payload, ensure_ascii=False, indent=2)
        raw_block = f"\n<details>\n<summary>원본 분석 데이터 스냅샷 (JSON)</summary>\n\n```json\n{raw_json}\n```\n\n</details>\n"

    content = f"""# [{module}] {target} 분석 보고서

---

## 1. 개요 (Overview)
| 항목 | 내용 |
| :--- | :--- |
| **수행 일시** | `{iso_ts}` |
| **요청 모듈** | `{module}` |
| **분석 대상** | `{target}` |

### 사용 기법
{tech_md}

### 인용 자료
{src_md}

---

## 2. 결과 (Executive Summary & Investment Opinion)

> **종합 투자의견 / 판정:** **{rating}**
>
> {bottom_line}

### 핵심 지표 스냅샷 (Tear Sheet)
| 핵심 항목 | 분석 결과 |
| :--- | :--- |
{tear_rows}

### 핵심 투자 포인트 (Investment Thesis Pillars)
{pillars_md}

### 주요 리스크 요인 (Risk Factors)
{risks_md}

---

## 3. 내용 (Reference Summary, Rationale & Chain of Thought)

### 참조자료 요약 (Summary of Referenced Data)
{ref_md}

### 판단의 근거 (Analytical Rationale & Evidence)
{rat_md}

### 사고의 흐름 (Chain of Thought)
{cot_md}
{raw_block}"""

    report_path.write_text(content, encoding="utf-8")
    _update_index(
        timestamp=iso_ts,
        module=module,
        target=target,
        rating=rating,
        rel_path=f"{date_str}/{filename}",
        bottom_line=bottom_line,
    )
    return report_path


def _update_index(
    timestamp: str,
    module: str,
    target: str,
    rating: str,
    rel_path: str,
    bottom_line: str,
) -> None:
    entries: list[dict[str, str]] = []
    if INDEX_JSON_PATH.exists():
        try:
            entries = json.loads(INDEX_JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            entries = []

    entries.insert(
        0,
        {
            "timestamp": timestamp,
            "module": module,
            "target": target,
            "rating": rating,
            "bottom_line": bottom_line,
            "path": rel_path,
        },
    )
    INDEX_JSON_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = "\n".join(
        f"| `{e['timestamp']}` | `{e['module']}` | `{e['target']}` | **{e['rating']}** | [{e['path']}]({e['path']}) |"
        for e in entries
    )
    index_md = f"""# M02_Analyzer 분석 보고서 저장소 (Report Repository)

모든 분석 모듈(`SM01`~`SM04`)에서 수행한 분석 결과가 자동 저장·누적되는 공식 보고서 저장소입니다.

| 수행 일시 | 요청 모듈 | 분석 대상 | 판정/의견 | 보고서 파일 |
| :--- | :--- | :--- | :--- | :--- |
{rows}
"""
    INDEX_MD_PATH.write_text(index_md, encoding="utf-8")
