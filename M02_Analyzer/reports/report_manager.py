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


def save_daily_discovery_report(payload: dict[str, Any]) -> Path:
    """Render a user-friendly daily global stock discovery Markdown report and update index."""
    now_kst = datetime.now(timezone.utc).astimezone()
    date_str = str(payload.get("generated_date") or now_kst.strftime("%Y-%m-%d"))
    iso_ts = str(payload.get("generated_at") or now_kst.isoformat(timespec="seconds"))

    day_dir = REPORTS_DIR / date_str
    day_dir.mkdir(parents=True, exist_ok=True)
    filename = f"daily_discovery_{date_str}.md"
    report_path = day_dir / filename
    latest_path = REPORTS_DIR / "daily_discovery_latest.md"

    horizons: dict[str, list[dict[str, Any]]] = payload.get("horizons", {})
    counts: dict[str, int] = payload.get("counts", {})
    total_scanned = sum(counts.values())
    top_tickers: list[str] = payload.get("top_tickers", [])

    horizon_meta = [
        ("long", "장기 유망종목 (1년 이상)", "성장 모멘텀 · 글로벌 공급망 재편 수혜 · 구조적 병목(SM06) 중심"),
        ("medium", "중기 유망종목 (3개월 ~ 1년 미만)", "실적 성장 가속도(Stat Trend) · 분기 리레이팅 · 공급망/해자 중심"),
        ("short", "단기 유망종목 (~3개월 미만)", "단기 가격 추세 정합성(Price Trend) · 변동성 · 단기 촉매 중심"),
    ]

    summary_rows: list[str] = []
    detail_sections: list[str] = []

    for h_key, h_title, h_desc in horizon_meta:
        items = horizons.get(h_key, [])
        detail_sections.append(f"### {h_title}\n> {h_desc}\n")
        if not items:
            detail_sections.append("- 금일 해당 시계 기준 충족 종목 없음\n")
            continue

        for rank, c in enumerate(items, 1):
            ticker = c.get("ticker", "-")
            name = c.get("name") or ticker
            mkt = c.get("market", "-")
            price_str = _fmt_num(c.get("price"))
            target_str = _fmt_num(c.get("target_price"))
            ret_pct = c.get("expected_return_pct")
            ret_str = f"+{float(ret_pct):.1f}%" if ret_pct is not None else "-"
            h_label = c.get("expected_horizon_label", "-")
            t_date = c.get("target_date", "-")
            reason = c.get("selection_reason", "-")
            h_tag = {"long": "장기", "medium": "중기", "short": "단기"}[h_key]
            dyn_w = c.get("dynamic_weights", {})
            w_str = (
                f"밸류 `{dyn_w.get('static_val', 0):.0%}` · 실적 `{dyn_w.get('stat_trend', 0):.0%}` · "
                f"추세 `{dyn_w.get('price_trend', 0):.0%}` · SM03 `{dyn_w.get('sm03_qual', 0):.0%}` · "
                f"SM06 `{dyn_w.get('sm06_causal', 0):.0%}`"
                if dyn_w else "-"
            )
            drivers_str = ", ".join(c.get("weight_drivers", [])) or "-"
            long_dw = c.get("long_dynamic_weights", {}) if h_key == "long" else {}
            long_w_line = (
                f"- **장기 전용 다이나믹 가중치**: 성장 `{long_dw.get('growth_momentum', 0):.0%}` · "
                f"공급망 `{long_dw.get('supply_chain', 0):.0%}` · SM06 `{long_dw.get('sm06_causal', 0):.0%}` · "
                f"SM03 `{long_dw.get('sm03_qual', 0):.0%}` · 밸류 `{long_dw.get('static_val', 0):.0%}`\n"
                if long_dw else ""
            )

            summary_rows.append(
                f"| **{h_tag}** | `{ticker}` | {name} | {mkt} | {price_str} | {target_str} | **{ret_str}** | {h_label} (`~{t_date}`) | {reason} |"
            )

            detail_sections.append(
                f"#### {rank}. `{ticker}` — {name} ({mkt})\n"
                f"- **현재가 / 목표가**: `{price_str}` → **`{target_str}`** (예상 상승 여력: **`{ret_str}`**)\n"
                f"- **예상 도달 시점**: **{h_label}** (목표 기준일: `{t_date}`)\n"
                f"- **핵심 지표**: PER `{_fmt_num(c.get('per'))}` · PBR `{_fmt_num(c.get('pbr'))}` · "
                f"ROE `{_fmt_num(c.get('roe_pct'), '%')}` · ROIC `{_fmt_num(c.get('roic_pct'), '%')}` · "
                f"내재가치 `{_fmt_num(c.get('intrinsic_value'))}`\n"
                f"- **트렌드·알파 점수**: Stat `{_fmt_num(c.get('stat_trend_score'), '', 1)}` · "
                f"Price `{_fmt_num(c.get('price_trend_score'), '', 1)}` · "
                f"SM03 `{_fmt_num(c.get('sm03_score'), '', 1)}` · "
                f"SM06 `{_fmt_num(c.get('sm06_score'), '', 1)}` · "
                f"공급망재편 `{_fmt_num(c.get('supply_chain_score'), '', 1)}` · "
                f"지정학 `{_fmt_num(c.get('geo_score'), '', 1)}`\n"
                f"- **다이나믹 가중치**: {w_str} (요인: {drivers_str})\n"
                f"{long_w_line}"
                f"- **선정 사유**: {reason}\n"
                f"- **예상치 산출 근거**: {c.get('forecast_basis', '-')}\n"
            )

    summary_table = "\n".join(summary_rows) if summary_rows else "| - | - | - | - | - | - | - | - | 발굴 종목 없음 |"
    details_md = "\n".join(detail_sections)
    scan_summary = ", ".join(f"`{m}`: {cnt}개" for m, cnt in counts.items())
    macro_label = payload.get("macro_context", {}).get("regime_label", "-")
    ai_applied = "반영됨 (`ai_qualitative_overrides.json`)" if payload.get("ai_overrides_applied") else "대기 중 (1차 정량+매크로+지정학 산출)"

    content = f"""# 글로벌 일일 유망종목 발굴 보고서 ({date_str})

---

## 1. 개요 (Overview)
| 항목 | 내용 |
| :--- | :--- |
| **생성 일시** | `{iso_ts}` |
| **데이터 출처** | `{payload.get('data_origin', 'LIVE')}` |
| **거시 레짐 (SM05)** | `{macro_label}` |
| **AI 정성평가 상태** | {ai_applied} |
| **스캔 시장 (총 {total_scanned}개 후보 스크리닝)** | {scan_summary} |
| **최종 엄선 공급 (M03·M04 전달)** | **총 {len(top_tickers)}종목** (장기 {len(horizons.get('long', []))} · 중기 {len(horizons.get('medium', []))} · 단기 {len(horizons.get('short', []))}) |

---

## 2. 투자 시계별 유망종목 한눈에 보기

| 분류 | 티커 | 종목명 | 시장 | 현재가 | 예상 목표가 | 예상 상승률 | 목표 기간 (도달 예상일) | 핵심 선정 사유 |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- |
{summary_table}

---

## 3. 시계별 상세 분석 및 목표치 근거

{details_md}

---

## 4. 유의사항 및 SM06 AI 정성평가 연동 안내
- 위 목표가와 도달 예상일은 **정량 밸류에이션(내재가치 괴리율)·실적 가속도·추세 강도** 기반의 모델 추정치이며, 실제 시장 변동성 및 거시 레짐(`M03_Strategy` / `M05_InvestmentExecutor` 리스크 한도)에 따라 조정될 수 있습니다.
- **SM06 정성평가**: 뉴스 기사 및 논문·R&D 과제에 대한 인과적 타당성·병목 여부는 `sm06-innovation-causal-analysis` 스킬을 통해 AI 에이전트가 원문을 직접 검토해 보완합니다.
"""

    report_path.write_text(content, encoding="utf-8")
    latest_path.write_text(content, encoding="utf-8")
    _update_index(
        timestamp=iso_ts,
        module="M02_DailyDiscovery",
        target=f"Global Top {len(top_tickers)} (Long/Med/Short)",
        rating=f"{len(top_tickers)} PICKED ({payload.get('data_origin', 'LIVE')})",
        rel_path=f"{date_str}/{filename}",
        bottom_line=f"전 세계 {len(counts)}개 시장 {total_scanned}개 후보 중 장기·중기·단기 각 3종목(총 {len(top_tickers)}종목) 엄선",
    )
    return report_path

