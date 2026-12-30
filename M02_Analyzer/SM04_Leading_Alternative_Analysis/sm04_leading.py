"""SM04_Leading_Alternative_Analysis: Leading & Alternative Data Signals Engine.

Powered by M01_Scraper (Korea Customs P×Q Trade API, Open DART supply-contract
disclosures, TradingView Analyst Consensus & Forward EPS, Google News RSS):
- S2M01: Trade & ASP (P×Q) Tracking
- S2M02: Backlog & Order Contract Tracking
- S2M03: Consensus Target Price & Earnings Revision Signals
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
for _p in (M01_ROOT, M02_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from reports.report_manager import _fmt_num, save_analysis_report  # noqa: E402
from scrapers.common import load_env_file, save_output  # noqa: E402
from scrapers.customs_trade_scraper import fetch_customs_trade  # noqa: E402
from scrapers.global_market_scraper import fetch_tradingview_fundamentals  # noqa: E402
from scrapers.google_news_rss_scraper import fetch_google_news_rss  # noqa: E402
from scrapers.opendart_scraper import fetch_disclosures  # noqa: E402

_TICKER_RE = re.compile(r"^[A-Za-z0-9._:\-^=]{1,24}$")
_CORP_CODE_RE = re.compile(r"^\d{8}$")
_YYMM_RE = re.compile(r"^\d{6}$")
_HS_RE = re.compile(r"^\d{2,10}$")
_COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")
_CONTRACT_RE = re.compile(r"(단일판매|공급계약|수주|납품|증설|신규시설투자)")
_SPINOFF_RE = re.compile(r"(분할|인적분할|물적분할|회사분할)")
_BUYBACK_RE = re.compile(r"(자기주식.*(취득|신탁|소각)|주식소각)")


def _safe_num(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def analyze_trade_asp(
    start_yymm: str,
    end_yymm: str,
    country: str,
    hs_code: str,
) -> dict[str, Any]:
    """S2M01: Compute monthly export USD, weight(kg), and ASP (USD/kg) via Korea Customs API."""
    if not (_YYMM_RE.match(start_yymm) and _YYMM_RE.match(end_yymm)):
        raise ValueError("start and end must be YYYYMM")
    if not _COUNTRY_RE.match(country):
        raise ValueError("country must be a 2-letter ISO code")
    if not _HS_RE.match(hs_code):
        raise ValueError("hs_code must be 2 to 10 digits")

    service_key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if not service_key:
        return {
            "status": "skipped",
            "reason": "DATA_GO_KR_SERVICE_KEY not set in M01_Scraper/.env",
        }

    try:
        rows = fetch_customs_trade(
            service_key=service_key,
            start_yymm=start_yymm,
            end_yymm=end_yymm,
            country_code=country.upper(),
            hs_code=hs_code,
        )
    except Exception as exc:
        return {
            "status": "unavailable",
            "reason": str(exc),
        }
    series: list[dict[str, Any]] = []
    for r in rows:
        yymm = r.get("year", "")
        if yymm == "총계":
            continue
        exp_dlr = _safe_num(r.get("expDlr"))
        exp_wgt = _safe_num(r.get("expWgt"))
        asp = round(exp_dlr / exp_wgt, 4) if exp_wgt > 0 else None
        series.append({
            "yymm": yymm,
            "export_usd": exp_dlr,
            "export_weight_kg": exp_wgt,
            "asp_usd_per_kg": asp,
            "import_usd": _safe_num(r.get("impDlr")),
        })

    mom_asp_pct = None
    if len(series) >= 2 and series[-2]["asp_usd_per_kg"] and series[-1]["asp_usd_per_kg"]:
        prev_asp = series[-2]["asp_usd_per_kg"]
        mom_asp_pct = round(((series[-1]["asp_usd_per_kg"] - prev_asp) / prev_asp) * 100, 2)

    return {
        "hs_code": hs_code,
        "country": country.upper(),
        "months_count": len(series),
        "latest_month": series[-1] if series else None,
        "latest_asp_mom_pct": mom_asp_pct,
        "series": series[-6:],
    }


def analyze_backlog_contracts(ticker: str, corp_code: str | None = None) -> dict[str, Any]:
    """S2M02: Scan Open DART supply contracts / capex filings & contract news."""
    contracts: list[dict[str, str]] = []
    if corp_code:
        if not _CORP_CODE_RE.match(corp_code.strip()):
            raise ValueError("corp_code must be an 8-digit string")
        api_key = os.environ.get("OPENDART_API_KEY", "").strip()
        if api_key:
            try:
                filings = fetch_disclosures(api_key, corp_code=corp_code.strip(), page_count=80)
                for f in filings:
                    title = f.get("report_nm", "")
                    if _CONTRACT_RE.search(title):
                        contracts.append({
                            "date": f.get("rcept_dt", ""),
                            "title": title,
                            "rcept_no": f.get("rcept_no", ""),
                        })
            except Exception:
                pass

    symbol_q = ticker.split(":")[-1]
    news: list[dict[str, Any]] = []
    try:
        news = fetch_google_news_rss(
            query=f'"{symbol_q}" (contract OR backlog OR order OR expansion OR 수주 OR 공급계약)',
            hl="ko" if ticker.startswith("KRX:") else "en-US",
            gl="KR" if ticker.startswith("KRX:") else "US",
            ceid="KR:ko" if ticker.startswith("KRX:") else "US:en",
            limit=4,
        )
    except Exception:
        news = []

    return {
        "opendart_contract_filings": contracts[:10],
        "contract_signal_count": len(contracts),
        "recent_order_news": [{"title": n.get("title"), "pubDate": n.get("pubDate")} for n in news],
    }


def analyze_consensus_revision(ticker: str) -> dict[str, Any]:
    """S2M03: Analyst Target Price Gap, Rating Distribution & Forward EPS Momentum."""
    rows = fetch_tradingview_fundamentals([ticker])
    if not rows:
        raise RuntimeError(f"No consensus data from M01_Scraper for {ticker}")
    fund = rows[0]

    close = _safe_num(fund.get("close"))
    pt_avg = _safe_num(fund.get("price_target_average"))
    pt_high = _safe_num(fund.get("price_target_high"))
    pt_low = _safe_num(fund.get("price_target_low"))
    upside_pct = round(((pt_avg - close) / close) * 100, 2) if (close > 0 and pt_avg > 0) else None

    eps_ttm = _safe_num(fund.get("earnings_per_share_diluted_ttm"))
    eps_fwd_q = _safe_num(fund.get("earnings_per_share_forecast_next_fq"))
    eps_fwd_ann = eps_fwd_q * 4.0 if eps_fwd_q else 0.0
    eps_momentum_pct = round(((eps_fwd_ann - eps_ttm) / abs(eps_ttm)) * 100, 2) if (eps_ttm != 0 and eps_fwd_ann != 0) else None

    buy = int(_safe_num(fund.get("recommendation_buy")))
    hold = int(_safe_num(fund.get("recommendation_hold")))
    sell = int(_safe_num(fund.get("recommendation_sell")))

    return {
        "ticker": fund.get("ticker"),
        "name": fund.get("description"),
        "current_price": close,
        "target_price": {"average": pt_avg, "high": pt_high, "low": pt_low},
        "target_upside_pct": upside_pct,
        "analyst_ratings": {"buy": buy, "hold": hold, "sell": sell},
        "eps_ttm": round(eps_ttm, 3),
        "eps_next_fq_forecast": round(eps_fwd_q, 3),
        "implied_eps_momentum_pct": eps_momentum_pct,
        "revision_signal": (
            "Positive Momentum" if (eps_momentum_pct and eps_momentum_pct > 5)
            else ("Flat/Mixed" if (eps_momentum_pct and eps_momentum_pct >= -5) else "Caution/Downward")
        ),
    }


def analyze_event_driven_signals(
    ticker: str,
    corp_code: str | None = None,
) -> dict[str, Any]:
    """S2M04 Event-Driven: Spin-off, Buyback/Cancellation & Index Liquidity signals."""
    spinoff_filings: list[dict[str, str]] = []
    buyback_filings: list[dict[str, str]] = []

    if corp_code and _CORP_CODE_RE.match(corp_code.strip()):
        api_key = os.environ.get("OPENDART_API_KEY", "").strip()
        if api_key:
            try:
                filings = fetch_disclosures(api_key, corp_code=corp_code.strip(), page_count=60)
                for f in filings:
                    title = f.get("report_nm", "")
                    item = {"date": f.get("rcept_dt", ""), "title": title, "rcept_no": f.get("rcept_no", "")}
                    if _SPINOFF_RE.search(title):
                        spinoff_filings.append(item)
                    if _BUYBACK_RE.search(title):
                        buyback_filings.append(item)
            except Exception:
                pass

    tv_rows = []
    try:
        tv_rows = fetch_tradingview_fundamentals([ticker])
    except Exception:
        tv_rows = []
    fund = tv_rows[0] if tv_rows else {}

    close = _safe_num(fund.get("close"))
    avg_vol = _safe_num(fund.get("average_volume_30d_calc"))
    adtv = close * avg_vol if (close > 0 and avg_vol > 0) else 0.0
    mcap = _safe_num(fund.get("market_cap_basic"))
    fcf = _safe_num(fund.get("free_cash_flow_ttm"))
    div_yield = _safe_num(fund.get("dividends_yield_current"))
    est_div_cash = mcap * (div_yield / 100.0) if (mcap > 0 and div_yield > 0) else 0.0
    fcf_to_div = round(fcf / est_div_cash, 2) if (fcf > 0 and est_div_cash > 0) else (1.5 if fcf > 0 else 0.8)

    return {
        "ticker": ticker,
        "spinoff_detected": len(spinoff_filings) > 0,
        "spinoff_filings": spinoff_filings[:5],
        "buyback_trust_or_cancel_filed": len(buyback_filings) > 0,
        "buyback_filings": buyback_filings[:5],
        "debt_to_equity_pct": round(_safe_num(fund.get("debt_to_equity")) * 100.0, 2),
        "operating_margin_pct": round(_safe_num(fund.get("operating_margin")), 2),
        "dividend_yield_pct": round(div_yield, 2),
        "fcf_to_dividend_ratio": fcf_to_div,
        "adtv": round(adtv, 2),
    }


def _write_sm04_report(result: dict[str, Any], clean_ticker: str, mode: str, corp_code: str | None) -> Path:
    cons = result.get("S2M03_consensus_revision") or analyze_consensus_revision(clean_ticker)
    bl = result.get("S2M02_backlog_utilization") or {}
    tr = result.get("S2M01_trade_asp_tracking") or {}

    upside = cons.get("target_upside_pct")
    eps_mom = cons.get("implied_eps_momentum_pct")
    rev_sig = cons.get("revision_signal", "Flat/Mixed")

    if "Positive" in rev_sig and (upside is not None and upside >= 15):
        rating = "POSITIVE LEADING SIGNAL (실적 상향·상승여력 우호)"
    elif eps_mom is not None and eps_mom < -5:
        rating = "CAUTION (EPS 모멘텀 둔화 주의)"
    else:
        rating = "NEUTRAL / WATCH (선행지표 혼조 — 추세 확인)"

    name = cons.get("name") or clean_ticker
    bottom_line = (
        f"{name} ({clean_ticker})의 컨센서스 평균 목표주가 괴리율은 {upside}%이며, "
        f"EPS 모멘텀은 {eps_mom}% ({rev_sig})로 집계되었습니다."
    )

    ratings = cons.get("analyst_ratings", {})
    tear_sheet = {
        "현재가": str(cons.get("current_price")),
        "컨센서스 목표가 (평균 / 상단 / 하단)": (
            f"{round(_safe_num(cons['target_price']['average']), 2)} / "
            f"{cons['target_price']['high']} / {cons['target_price']['low']}"
        ),
        "목표가 상승여력 (Upside)": f"{upside}%",
        "투자의견 분포 (Buy / Hold / Sell)": f"{ratings.get('buy', 0)} / {ratings.get('hold', 0)} / {ratings.get('sell', 0)}",
        "EPS TTM vs Next FQ": f"{cons.get('eps_ttm')} vs {cons.get('eps_next_fq_forecast')} (모멘텀 {eps_mom}%)",
        "리비전 시그널": rev_sig,
        "수주·증설 공시 건수": str(bl.get("contract_signal_count", "-")),
        "관세청 ASP MoM 변화": f"{tr.get('latest_asp_mom_pct')}%" if tr.get("latest_asp_mom_pct") is not None else "-",
    }

    pillars = [
        f"컨센서스 기대치: 평균 목표가 대비 {upside}% 괴리율 및 Buy 비중 {ratings.get('buy', 0)}건.",
        f"이익 추정치 모멘텀: {rev_sig} (Trailing 대비 선행 분기 연율화 EPS {eps_mom}% 변화).",
    ]
    if bl.get("recent_order_news"):
        pillars.append(f"수주/증설 뉴스: {bl['recent_order_news'][0].get('title')}")
    if tr.get("latest_month"):
        lm = tr["latest_month"]
        pillars.append(f"관세청 {tr.get('hs_code')} ({tr.get('country')}) 최신월({lm.get('yymm')}): 수출 {_fmt_num(lm.get('export_usd'), ' USD')}, ASP {lm.get('asp_usd_per_kg')} USD/kg")

    risks = [
        "목표주가 괴리율 왜곡 가능성: 주가 선반영 하락 후 애널리스트 목표가 하향 지연 여부 점검 필요.",
        "잠정/월간 무역통계 조업일수 변동성 및 단일 수주 공시의 매출 인식 시점 차이.",
    ]

    techniques = [
        "S2M01 관세청 수출입 P×Q 및 ASP 추적" if mode in ("all", "trade-asp") else None,
        "S2M02 수주잔고·공급계약·증설 공시 추적" if mode in ("all", "backlog") else None,
        "S2M03 컨센서스 목표주가·EPS 리비전 모멘텀" if mode in ("all", "consensus") else None,
    ]
    sources = ["M01_Scraper: global_market_scraper.py fundamentals (TradingView Analyst Targets & EPS)"]
    if corp_code:
        sources.append("M01_Scraper: opendart_scraper.py disclosures (단일판매·공급계약/증설)")
    if mode in ("all", "trade-asp") and tr.get("status") != "skipped":
        sources.append("M01_Scraper: customs_trade_scraper.py (관세청 HS코드별 수출입)")
    if bl.get("recent_order_news"):
        sources.append("M01_Scraper: google_news_rss_scraper.py (수주·계약 뉴스)")

    ref_summary = [
        f"현재가 {cons.get('current_price')}, 목표주가 평균 {cons['target_price']['average']}",
        f"EPS TTM {cons.get('eps_ttm')}, 차기 분기 추정 EPS {cons.get('eps_next_fq_forecast')}",
        f"공급계약/수주 공시 {bl.get('contract_signal_count', 0)}건, 관련 뉴스 {len(bl.get('recent_order_news', []))}건",
    ]
    rationale = [
        f"애널리스트 리비전: EPS 모멘텀 {eps_mom}%는 시장 기대치의 방향성({rev_sig})을 시사.",
        f"목표가 괴리율 {upside}%와 Buy/Hold/Sell 분포({ratings.get('buy', 0)}/{ratings.get('hold', 0)}/{ratings.get('sell', 0)})를 교차 검증.",
    ]
    cot = [
        f"[선행 데이터 수집] M01_Scraper를 통해 {clean_ticker}의 컨센서스·수주 공시·무역(P×Q) 지표를 수집했습니다.",
        f"[기대치 변화 점검] Trailing EPS({cons.get('eps_ttm')}) 대비 선행 EPS 모멘텀({eps_mom}%)으로 리비전 방향을 판별했습니다.",
        f"[실물/수주 교차확인] 공시 {bl.get('contract_signal_count', 0)}건 및 수주 뉴스·수출 ASP 흐름으로 매출 가시성을 대조했습니다.",
        f"[최종 결론] 선행 시그널을 종합해 '{rating}'으로 요약했습니다.",
    ]

    return save_analysis_report(
        module="SM04_Leading_Alternative_Analysis",
        target=f"{name} ({clean_ticker})",
        techniques=[t for t in techniques if t],
        sources=sources,
        rating=rating,
        bottom_line=bottom_line,
        tear_sheet=tear_sheet,
        investment_pillars=pillars,
        risk_factors=risks,
        reference_summary=ref_summary,
        rationale=rationale,
        chain_of_thought=cot,
        raw_payload=result,
    )


def main() -> None:
    load_env_file(M01_ROOT / ".env")
    parser = argparse.ArgumentParser(description="SM04 Leading & Alternative Analysis CLI (powered by M01_Scraper)")
    parser.add_argument("--ticker", required=True, help="Exchange:Symbol (e.g. NASDAQ:NVDA, KRX:005930)")
    parser.add_argument(
        "--mode",
        default="all",
        choices=["all", "trade-asp", "backlog", "consensus"],
    )
    parser.add_argument("--corp-code", help="Optional 8-digit Open DART corp_code")
    parser.add_argument("--hs-code", default="854232", help="HS code for S2M01 (default: 854232 memory IC)")
    parser.add_argument("--country", default="US", help="2-letter partner country for S2M01 (default: US)")
    parser.add_argument("--start", default="202601", help="YYYYMM start for S2M01")
    parser.add_argument("--end", default="202612", help="YYYYMM end for S2M01")
    parser.add_argument("--no-report", action="store_true", help="Skip saving markdown report to reports/")
    parser.add_argument("--out", help="Optional output file path (.json)")

    args = parser.parse_args()
    clean_ticker = args.ticker.strip()
    if not _TICKER_RE.match(clean_ticker):
        raise ValueError(f"Invalid ticker format: {args.ticker}")

    result: dict[str, Any] = {
        "module": "SM04_Leading_Alternative_Analysis",
        "ticker": clean_ticker,
        "data_source": "M01_Scraper (Korea Customs + Open DART + TradingView + Google News)",
    }
    if args.mode in ("all", "trade-asp"):
        result["S2M01_trade_asp_tracking"] = analyze_trade_asp(args.start, args.end, args.country, args.hs_code)
    if args.mode in ("all", "backlog"):
        result["S2M02_backlog_utilization"] = analyze_backlog_contracts(clean_ticker, args.corp_code)
    if args.mode in ("all", "consensus"):
        result["S2M03_consensus_revision"] = analyze_consensus_revision(clean_ticker)

    if not args.no_report:
        rpath = _write_sm04_report(result, clean_ticker, args.mode, args.corp_code)
        result["report_path"] = str(rpath)

    save_output(result, args.out)


if __name__ == "__main__":
    main()
