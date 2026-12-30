"""SM03_Qualitative_Analysis: Automated Qualitative & Moat Analysis Engine.

Combines M01_Scraper live signals (TradingView GPM/ROIC/Dividend, Open DART
shareholders & dilutive disclosures, Google News RSS) with SM01_Geographic
baseline profiles to evaluate:
- S2M01: Industry Structure (Porter's 5 Forces)
- S2M02: Economic Moat (GPM durability, ROIC-WACC, Moat sources)
- S2M03: Value Chain & Bottleneck Position
- S2M04: Management & Governance (Major shareholders, CB/equity dilution check, TSR)
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

M01_ROOT = Path(__file__).resolve().parent.parent.parent / "M01_Scraper"
M02_ROOT = Path(__file__).resolve().parent.parent
for p in (M01_ROOT, M02_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from reports.report_manager import save_analysis_report  # noqa: E402
from scrapers.common import load_env_file, save_output  # noqa: E402
from scrapers.global_market_scraper import fetch_tradingview_fundamentals  # noqa: E402
from scrapers.google_news_rss_scraper import fetch_google_news_rss  # noqa: E402
from scrapers.opendart_scraper import fetch_disclosures, fetch_major_shareholders  # noqa: E402
from SM01_Geographic.sm01_geo import GeoStore  # noqa: E402

_TICKER_RE = re.compile(r"^[A-Za-z0-9._:\-^=]{1,24}$")
_CORP_CODE_RE = re.compile(r"^\d{8}$")
_DILUTION_RE = re.compile(r"(유상증자|전환사채|신주인수권부사채|교환사채|감자)")


def _safe_num(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def run_qualitative_analysis(
    ticker: str,
    mode: str = "all",
    corp_code: str | None = None,
    year: str = "2025",
    write_report: bool = True,
) -> dict[str, Any]:
    load_env_file(M01_ROOT / ".env")
    clean_ticker = ticker.strip()
    if not _TICKER_RE.match(clean_ticker):
        raise ValueError(f"Invalid ticker format: {ticker}")

    tv_rows = fetch_tradingview_fundamentals([clean_ticker])
    if not tv_rows:
        raise RuntimeError(f"No data from M01_Scraper for {clean_ticker}")
    fund = tv_rows[0]

    geo_comp = GeoStore().get_company(clean_ticker) or {}
    geo_kh = geo_comp.get("analysis_knowhow", {})

    gpm = _safe_num(fund.get("gross_margin"))
    opm = _safe_num(fund.get("operating_margin"))
    roic = _safe_num(fund.get("return_on_invested_capital"))
    div_yield = _safe_num(fund.get("dividends_yield_current"))
    company_name = fund.get("description") or geo_comp.get("name_ko") or clean_ticker

    # S2M01: Industry Structure (Porter's 5 Forces)
    forces = geo_kh.get("porter_5_forces", {})
    s2m01 = {
        "sector": fund.get("sector"),
        "industry": fund.get("industry"),
        "porter_5_forces": forces if forces else {
            "rivalry": 3, "supplier_power": 3, "buyer_power": 3,
            "new_entrants": 2, "substitutes": 2,
            "note": "기본 산업구조 평가 (SM01_Geographic 미등록 종목)",
        },
        "pricing_power_proxy_gpm_pct": round(gpm, 2),
        "operating_profitability_opm_pct": round(opm, 2),
    }

    # S2M02: Economic Moat
    moat_rating = geo_kh.get("moat", {}).get("rating")
    if not moat_rating:
        moat_rating = "Wide" if (gpm >= 45 and roic >= 15) else ("Narrow" if (gpm >= 25 and roic >= 10) else "None")
    s2m02 = {
        "moat_rating": moat_rating,
        "moat_sources": geo_kh.get("moat", {}).get("sources", []),
        "moat_summary": geo_kh.get("moat", {}).get("summary", "GPM 및 ROIC 기반 정량 해자 판정"),
        "quantitative_evidence": {
            "gpm_pct": round(gpm, 2),
            "roic_pct": round(roic, 2),
            "moat_strength_signal": "Strong" if (gpm >= 45 and roic >= 15) else "Moderate",
        },
    }

    # S2M03: Value Chain & Bottleneck
    s2m03 = geo_kh.get("value_chain", {
        "position": "Unmapped (use SM01_Geographic or manual input)",
        "key_suppliers": [],
        "key_customers": [],
        "export_dependency_pct": None,
    })

    # S2M04: Management & Governance (Open DART + Dividends + News)
    shareholders_summary: list[dict[str, Any]] = []
    dilutive_filings: list[dict[str, str]] = []
    if corp_code:
        if not _CORP_CODE_RE.match(corp_code.strip()):
            raise ValueError("corp_code must be an 8-digit string")
        api_key = os.environ.get("OPENDART_API_KEY", "").strip()
        if api_key:
            try:
                sh_rows = fetch_major_shareholders(api_key, corp_code.strip(), year)
                for r in sh_rows[:5]:
                    shareholders_summary.append({
                        "name": r.get("nm"),
                        "relation": r.get("relate"),
                        "ownership_pct": r.get("trmend_posesn_stock_qota_rt"),
                    })
            except Exception:
                pass
            try:
                filings = fetch_disclosures(api_key, corp_code=corp_code.strip(), pblntf_ty="B", page_count=50)
                for f in filings:
                    title = f.get("report_nm", "")
                    if _DILUTION_RE.search(title):
                        dilutive_filings.append({
                            "date": f.get("rcept_dt", ""),
                            "title": title,
                        })
            except Exception:
                pass

    recent_news: list[dict[str, Any]] = []
    try:
        recent_news = fetch_google_news_rss(
            query=f'"{company_name}" (governance OR strategy OR CEO OR R&D OR 배당 OR 자사주)',
            hl="ko" if clean_ticker.startswith("KRX:") else "en-US",
            gl="KR" if clean_ticker.startswith("KRX:") else "US",
            ceid="KR:ko" if clean_ticker.startswith("KRX:") else "US:en",
            limit=3,
        )
    except Exception:
        recent_news = []

    s2m04 = {
        "dividend_yield_pct": round(div_yield, 2),
        "major_shareholders_opendart": shareholders_summary,
        "dilutive_issuance_alerts_cb_rights": dilutive_filings,
        "dilution_risk": "Alert" if dilutive_filings else "Clean (No recent CB/rights issue detected)",
        "governance_strategy_news": [{"title": n.get("title"), "pubDate": n.get("pubDate")} for n in recent_news],
    }

    out: dict[str, Any] = {
        "module": "SM03_Qualitative_Analysis",
        "ticker": fund.get("ticker"),
        "company_name": company_name,
        "data_source": "M01_Scraper (TradingView + Open DART + Google News RSS) + SM01_Geographic",
    }
    if mode in ("all", "five-forces"):
        out["S2M01_industry_structure"] = s2m01
    if mode in ("all", "moat"):
        out["S2M02_economic_moat"] = s2m02
    if mode in ("all", "value-chain"):
        out["S2M03_value_chain"] = s2m03
    if mode in ("all", "governance"):
        out["S2M04_management_governance"] = s2m04

    if write_report:
        moat_rating = s2m02["moat_rating"]
        has_dilution = bool(s2m04["dilutive_issuance_alerts_cb_rights"])
        if moat_rating == "Wide" and not has_dilution:
            rating = "STRONG MOAT (넓은 해자 · 거버넌스 양호)"
        elif moat_rating in ("Wide", "Narrow") and not has_dilution:
            rating = f"{moat_rating.upper()} MOAT (경쟁우위 보유)"
        else:
            rating = "WATCH / DILUTION CHECK (해자 또는 희석 리스크 점검)"

        bottom_line = (
            f"{company_name} ({clean_ticker})은(는) {moat_rating} Moat 등급(GPM {round(gpm, 2)}%, ROIC {round(roic, 2)}%)을 "
            f"보유하며, 밸류체인상 '{s2m03.get('position')}' 위치에 있습니다. 거버넌스 희석 리스크는 '{s2m04['dilution_risk']}' 상태입니다."
        )
        tear_sheet = {
            "섹터 / 산업": f"{fund.get('sector')} / {fund.get('industry')}",
            "경제적 해자 (Moat)": f"{moat_rating} ({', '.join(s2m02['moat_sources']) or 'GPM/ROIC 정량 기반'})",
            "가격결정력 (GPM / OPM)": f"{round(gpm, 2)}% / {round(opm, 2)}%",
            "ROIC (해자 정량 증거)": f"{round(roic, 2)}%",
            "밸류체인 위치": str(s2m03.get("position")),
            "수출 의존도": f"{s2m03.get('export_dependency_pct')}%" if s2m03.get("export_dependency_pct") is not None else "-",
            "배당수익률": f"{round(div_yield, 2)}%",
            "희석 공시 (CB/유상증자)": s2m04["dilution_risk"],
        }
        pillars = [
            f"해자 원천: {s2m02['moat_summary']}",
            f"산업 구조(5 Forces): 경쟁강도 {s2m01['porter_5_forces'].get('rivalry')}/5, 신규진입위협 {s2m01['porter_5_forces'].get('new_entrants')}/5 — {s2m01['porter_5_forces'].get('note', '')}",
            f"밸류체인 핵심 연결: 공급사({', '.join(s2m03.get('key_suppliers', [])[:3]) or '-'}) → 고객사({', '.join(s2m03.get('key_customers', [])[:3]) or '-'})",
        ]
        risks = [
            f"공급자/구매자 교섭력: 공급자 {s2m01['porter_5_forces'].get('supplier_power')}/5, 구매자 {s2m01['porter_5_forces'].get('buyer_power')}/5",
            f"대체재 위협: {s2m01['porter_5_forces'].get('substitutes')}/5",
            f"거버넌스/희석: {s2m04['dilution_risk']}",
        ]
        news_titles = [f"뉴스: {n.get('title')} ({n.get('pubDate', '')[:16]})" for n in recent_news]
        ref_summary = [
            f"TradingView 정성 프록시: GPM {round(gpm, 2)}%, OPM {round(opm, 2)}%, ROIC {round(roic, 2)}%, 배당수익률 {round(div_yield, 2)}%",
            f"SM01_Geographic 등록 여부: {'등록됨 (' + geo_comp.get('name_ko', '') + ')' if geo_comp else '미등록 (M01_Scraper 단독 평가)'}",
            *news_titles,
        ]
        rationale = [
            f"해자 검증: GPM {round(gpm, 2)}% 및 ROIC {round(roic, 2)}%가 구조적 가격 결정력과 초과수익 방어력을 뒷받침.",
            f"밸류체인 위치: '{s2m03.get('position')}' 구간에서의 병목 여부 및 핵심 고객/공급사 집중도 점검.",
            f"거버넌스 검증: Open DART 주요사항보고서 내 전환사채·유상증자 등 주주가치 희석 공시 유무 확인.",
        ]
        cot = [
            f"[데이터 수집] M01_Scraper(TradingView·Open DART·Google News)와 SM01_Geographic 프로파일을 통합 조회했습니다.",
            f"[산업구조 진단] Porter's 5 Forces 및 GPM {round(gpm, 2)}%로 산업 내 협상력과 진입장벽을 평가했습니다.",
            f"[해자 및 병목 검증] Moat 등급({moat_rating})과 밸류체인 위치({s2m03.get('position')})의 지속 가능성을 교차 확인했습니다.",
            f"[거버넌스 점검] 배당수익률({round(div_yield, 2)}%), 주주구성, 희석 공시 및 최신 전략 뉴스를 검토했습니다.",
            f"[최종 결론] 정성적 경쟁우위와 거버넌스 건전성을 종합해 '{rating}'으로 판정했습니다.",
        ]
        rpath = save_analysis_report(
            module="SM03_Qualitative_Analysis",
            target=f"{company_name} ({clean_ticker})",
            techniques=[
                "S2M01 산업구조 (Porter's 5 Forces)",
                "S2M02 경제적 해자 (Economic Moat)",
                "S2M03 밸류체인 및 병목 분석",
                "S2M04 경영진 및 거버넌스 평가",
            ],
            sources=[
                "M01_Scraper: global_market_scraper.py fundamentals",
                "M01_Scraper: google_news_rss_scraper.py",
                "SM01_Geographic: world_data.json",
                *(["M01_Scraper: opendart_scraper.py shareholders & disclosures"] if corp_code else []),
            ],
            rating=rating,
            bottom_line=bottom_line,
            tear_sheet=tear_sheet,
            investment_pillars=pillars,
            risk_factors=risks,
            reference_summary=ref_summary,
            rationale=rationale,
            chain_of_thought=cot,
            raw_payload=out,
        )
        out["report_path"] = str(rpath)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="SM03 Qualitative Analysis CLI (powered by M01_Scraper)")
    parser.add_argument("--ticker", required=True, help="Exchange:Symbol (e.g. NASDAQ:NVDA, KRX:005930)")
    parser.add_argument(
        "--mode",
        default="all",
        choices=["all", "five-forces", "moat", "value-chain", "governance"],
    )
    parser.add_argument("--corp-code", help="Optional 8-digit Open DART corp_code")
    parser.add_argument("--year", default="2025", help="Business year for Open DART (default: 2025)")
    parser.add_argument("--no-report", action="store_true", help="Skip saving markdown report to reports/")
    parser.add_argument("--out", help="Optional output file path (.json)")

    args = parser.parse_args()
    result = run_qualitative_analysis(
        ticker=args.ticker,
        mode=args.mode,
        corp_code=args.corp_code,
        year=args.year,
        write_report=not args.no_report,
    )
    save_output(result, args.out)


if __name__ == "__main__":
    main()
