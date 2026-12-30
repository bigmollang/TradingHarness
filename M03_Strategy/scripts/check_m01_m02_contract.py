"""Contract & Gap Audit between M03_Strategy, M01_Scraper, and M02_Analyzer.

Whenever a strategy in M03_Strategy (strategy_methods.json or *.md) is added or
modified, run this script to determine whether M01_Scraper (raw data) or
M02_Analyzer (analysis) needs to be updated.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
M01_ROOT = WORKSPACE_ROOT.parent / "M01_Scraper"
M02_ROOT = WORKSPACE_ROOT.parent / "M02_Analyzer"

# Maps every strategy/sub-strategy metric in strategy_methods.json to its
# required M01_Scraper columns/functions and M02_Analyzer modules/functions.
METRIC_CONTRACT: dict[str, dict[str, Any]] = {
    # SM01
    "내재가치 괴리율": {"m01_tv": ["close"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "run_analysis")]},
    "ROE/ROIC": {"m01_tv": ["return_on_equity", "return_on_invested_capital"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_capital_efficiency")]},
    "PEG": {"m01_tv": ["price_earnings_growth_ttm"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_relative_valuation")]},
    "EPS 리비전": {"m01_tv": ["earnings_per_share_forecast_next_fq"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_consensus_revision")]},
    "베타(Beta)": {"m01_tv": ["beta_1_year"], "m02": []},
    "PER": {"m01_tv": ["price_earnings_ttm"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_relative_valuation")]},
    "PBR": {"m01_tv": ["price_book_fq"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_relative_valuation")]},
    "EV/EBITDA": {"m01_tv": ["enterprise_value_ebitda_ttm"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_relative_valuation")]},
    "ROE": {"m01_tv": ["return_on_equity"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_capital_efficiency")]},
    "ROIC-WACC Spread": {"m01_tv": ["return_on_invested_capital"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_capital_efficiency")]},
    "안전마진(%)": {"m01_tv": ["close"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_dcf_and_rim")]},
    "순노출도(Net Exposure)": {"m01_tv": ["beta_1_year"], "m02": []},
    "상관계수": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "헤지 비율": {"m01_tv": ["beta_1_year"], "m02": []},
    "MDD": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "EPS 리비전(1M/3M)": {"m01_tv": ["earnings_per_share_forecast_next_fq"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_consensus_revision")]},
    "매출 성장률(YoY)": {"m01_tv": ["total_revenue_yoy_growth_ttm"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "analyze_financial_statements")]},
    "어닝 서프라이즈율": {"m01_tv": ["earnings_per_share_diluted_ttm"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_consensus_revision")]},
    # SM02
    "실질금리": {"m01_fn": [("scrapers.macro_snapshot", "fetch_macro_snapshot")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "장단기 금리차": {"m01_fn": [("scrapers.macro_snapshot", "fetch_macro_snapshot")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "CPI/PCE": {"m01_fn": [("scrapers.macro_snapshot", "fetch_macro_snapshot")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "원/달러 환율": {"m01_fn": [("scrapers.global_market_scraper", "fetch_frankfurter_fx")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "OECD CLI": {"m01_fn": [("scrapers.worldbank_oecd_scraper", "fetch_oecd_data")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "포트폴리오 변동성": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "자산군 상관계수": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "듀레이션": {"m01_fn": [("scrapers.macro_snapshot", "fetch_macro_snapshot")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "리밸런싱 임계치": {"m01_fn": [], "m02": []},
    "HS코드 수출입 추이": {"m01_fn": [("scrapers.customs_trade_scraper", "fetch_customs_trade")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_trade_asp")]},
    "국가별 GDP 성장률": {"m01_fn": [("scrapers.worldbank_oecd_scraper", "fetch_worldbank_indicator")], "m02": []},
    "원가 전가력": {"m01_tv": ["gross_margin"], "m02": [("SM03_Qualitative_Analysis.sm03_qual", "run_qualitative_analysis")]},
    "USD/KRW": {"m01_fn": [("scrapers.global_market_scraper", "fetch_frankfurter_fx")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "한미 금리차": {"m01_fn": [("scrapers.macro_snapshot", "fetch_macro_snapshot")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    "DXY(달러인덱스)": {"m01_fn": [("scrapers.macro_snapshot", "fetch_macro_snapshot")], "m02": [("SM05_Macro_Analysis.sm05_macro", "analyze_macro_regime")]},
    # SM03
    "이벤트 발생일": {"m01_fn": [("scrapers.opendart_scraper", "fetch_disclosures")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "괴리율/할인율": {"m01_tv": ["close"], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "run_analysis")]},
    "수급 유입 추정액": {"m01_tv": ["average_volume_30d_calc"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "FCF 여력": {"m01_tv": ["free_cash_flow_ttm"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "부채 승계 구조": {"m01_tv": ["debt_to_equity"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "본업 영업이익률": {"m01_tv": ["operating_margin"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "초기 수급 매도 강도": {"m01_tv": ["average_volume_30d_calc"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "총주주환원율(TSR)": {"m01_tv": ["dividends_yield_current"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "자사주 소각 비율": {"m01_fn": [("scrapers.opendart_scraper", "fetch_disclosures")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "FCF/배당 비율": {"m01_tv": ["free_cash_flow_ttm", "dividends_yield_current"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "수출액/중량(ASP)": {"m01_fn": [("scrapers.customs_trade_scraper", "fetch_customs_trade")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_trade_asp")]},
    "수주잔고": {"m01_fn": [("scrapers.opendart_scraper", "fetch_disclosures")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_backlog_contracts")]},
    "가동률(%)": {"m01_fn": [("scrapers.opendart_scraper", "fetch_disclosures")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_backlog_contracts")]},
    "Book-to-Bill": {"m01_fn": [("scrapers.opendart_scraper", "fetch_disclosures")], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_backlog_contracts")]},
    "패시브 유입 추정액/일평균 거래대금": {"m01_tv": ["average_volume_30d_calc"], "m02": [("SM04_Leading_Alternative_Analysis.sm04_leading", "analyze_event_driven_signals")]},
    "편입 일정(D-Day)": {"m01_fn": [("scrapers.google_news_rss_scraper", "fetch_google_news_rss")], "m02": []},
    # SM04
    "CAGR": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "Sharpe Ratio": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "승률": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "손익비": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    # Universal pre-open market hours & reservation policy
    "장운영시간/예약거래": {"m01_fn": [("scrapers.market_hours", "get_market_status")], "m02": []},
    "이동평균선": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "3M/6M/12M 수익률": {"m01_tv": ["Perf.3M", "Perf.6M", "Perf.Y"], "m02": []},
    "ATR": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "Value Score": {"m01_tv": ["price_earnings_ttm", "price_book_fq"], "m02": []},
    "Quality Score": {"m01_tv": ["return_on_equity", "gross_margin", "debt_to_equity"], "m02": []},
    "Momentum Score": {"m01_tv": ["Perf.6M"], "m02": []},
    "리밸런싱 주기": {"m01_fn": [], "m02": []},
    "RSI(2~14)": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "볼린저밴드 %B": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "200일 이동평균선": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    # SM05
    "분배율(연%)": {"m01_tv": ["dividends_yield_current"], "m02": []},
    "20일 표준편차": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "실현 변동성": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "월 분배율": {"m01_tv": ["dividends_yield_current"], "m02": []},
    "총수익률(TR)": {"m01_tv": ["Perf.Y"], "m02": []},
    "상승 참여율": {"m01_tv": ["Perf.Y"], "m02": []},
    "목표 변동성(%)": {"m01_fn": [], "m02": []},
    "20일 실현 변동성": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    "위험자산/현금 비중": {"m01_fn": [("scrapers.global_market_scraper", "fetch_yahoo_chart")], "m02": []},
    # User Proprietary Extensions (SM01/SM02 updates + SM06)
    "로드맵 병목 필수도": {"m01_fn": [("scrapers.research_paper_scraper", "fetch_openalex_papers")], "m02": [("SM06_Innovation_Causal_Analysis.sm06_innovation_causal", "analyze_frontier_paper_beneficiaries")]},
    "뉴스 인과 사슬 확신도": {"m01_fn": [("scrapers.google_news_rss_scraper", "fetch_google_news_rss")], "m02": [("SM06_Innovation_Causal_Analysis.sm06_innovation_causal", "analyze_news_causal_chain")]},
    "국책과제/펀딩 점유율": {"m01_fn": [("scrapers.research_paper_scraper", "fetch_ntis_projects"), ("scrapers.research_paper_scraper", "fetch_openalex_papers")], "m02": [("SM06_Innovation_Causal_Analysis.sm06_innovation_causal", "analyze_rnd_funding_dominance")]},
    "논문 피인용·모멘텀": {"m01_fn": [("scrapers.research_paper_scraper", "fetch_openalex_papers")], "m02": [("SM06_Innovation_Causal_Analysis.sm06_innovation_causal", "analyze_frontier_paper_beneficiaries")]},
    "수혜기업 매핑 점수": {"m01_fn": [("scrapers.research_paper_scraper", "fetch_openalex_papers")], "m02": [("SM06_Innovation_Causal_Analysis.sm06_innovation_causal", "analyze_frontier_paper_beneficiaries")]},
    # Mid/Small-Cap Discovery
    "시총 구간(Mid/Small-Cap)": {"m01_fn": [("scrapers.mid_small_cap_screener", "scan_mid_small_caps")], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "screen_mid_small_cap_candidates")]},
    "유동성 하한(ADTV)": {"m01_fn": [("scrapers.mid_small_cap_screener", "scan_mid_small_caps")], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "screen_mid_small_cap_candidates")]},
    "스탯 트렌드(가속도)": {"m01_fn": [("scrapers.mid_small_cap_screener", "scan_mid_small_caps")], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "screen_mid_small_cap_candidates")]},
    "주가 트렌드(추세 정합성)": {"m01_fn": [("scrapers.mid_small_cap_screener", "scan_mid_small_caps")], "m02": [("SM02_Quantitative_Analysis.sm02_quant", "screen_mid_small_cap_candidates")]},
}


def audit_contracts() -> dict[str, Any]:
    for p in (M01_ROOT, M02_ROOT):
        if p.exists() and str(p) not in sys.path:
            sys.path.insert(0, str(p))

    with (WORKSPACE_ROOT / "strategy_methods.json").open("r", encoding="utf-8") as f:
        spec = json.load(f)

    from scrapers.global_market_scraper import TV_FUNDAMENTAL_COLUMNS

    tv_cols = set(TV_FUNDAMENTAL_COLUMNS)
    unmapped_metrics: list[str] = []
    m01_gaps: list[str] = []
    m02_gaps: list[str] = []

    all_metrics: set[str] = set()
    for sm in spec.get("strategies", []):
        all_metrics.update(sm.get("metrics", []))
        for s2m in sm.get("children", []):
            all_metrics.update(s2m.get("metrics", []))

    for metric in sorted(all_metrics):
        contract = METRIC_CONTRACT.get(metric)
        if contract is None:
            unmapped_metrics.append(metric)
            continue
        for col in contract.get("m01_tv", []):
            if col not in tv_cols:
                m01_gaps.append(f"Missing TradingView column '{col}' for metric '{metric}'")
        for mod_name, fn_name in contract.get("m01_fn", []):
            try:
                mod = importlib.import_module(mod_name)
                if not hasattr(mod, fn_name):
                    m01_gaps.append(f"Missing M01 function '{mod_name}.{fn_name}' for metric '{metric}'")
            except Exception as exc:
                m01_gaps.append(f"Cannot import M01 module '{mod_name}' ({exc}) for metric '{metric}'")
        for mod_name, fn_name in contract.get("m02", []):
            try:
                mod = importlib.import_module(mod_name)
                if not hasattr(mod, fn_name):
                    m02_gaps.append(f"Missing M02 function '{mod_name}.{fn_name}' for metric '{metric}'")
            except Exception as exc:
                m02_gaps.append(f"Cannot import M02 module '{mod_name}' ({exc}) for metric '{metric}'")

    ok = not (unmapped_metrics or m01_gaps or m02_gaps)
    cross = audit_cross_module_contracts()
    return {
        "status": "PASS" if (ok and cross["status"] == "PASS") else "ACTION_REQUIRED",
        "checked_metrics_count": len(all_metrics),
        "unmapped_metrics": unmapped_metrics,
        "m01_gaps": sorted(set(m01_gaps)),
        "m02_gaps": sorted(set(m02_gaps)),
        "cross_module_contract": cross,
    }


EXPECTED_STRATEGY_IDS: tuple[str, ...] = ("SM01", "SM02", "SM03", "SM04", "SM05", "SM06")


def audit_cross_module_contracts(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate strategy names (SM01~SM06), units, and data_origin contracts across M01~M06."""
    ovr = overrides or {}
    gaps: list[str] = []

    m04_scripts = WORKSPACE_ROOT.parent / "M04_PaperTrading" / "scripts"
    m05_scripts = WORKSPACE_ROOT.parent / "M05_InvestmentExecutor" / "scripts"
    m06_scripts = WORKSPACE_ROOT.parent / "M06_Monitor" / "scripts"
    for p in (m04_scripts, m05_scripts, m06_scripts):
        if p.exists() and str(p) not in sys.path:
            sys.path.insert(0, str(p))

    spec = ovr.get("strategy_methods")
    if spec is None:
        with (WORKSPACE_ROOT / "strategy_methods.json").open("r", encoding="utf-8") as f:
            spec = json.load(f)

    level1_raw = str(spec.get("naming_convention", {}).get("level_1", ""))
    level1_ids = [s.strip() for s in level1_raw.split(",") if s.strip()]
    strategy_ids = [s.get("id", "") for s in spec.get("strategies", [])]
    expected_set = set(EXPECTED_STRATEGY_IDS)
    if set(level1_ids) != expected_set:
        gaps.append(f"M03 naming_convention.level_1 mismatch: {level1_ids} != {list(EXPECTED_STRATEGY_IDS)}")
    if set(strategy_ids) != expected_set:
        gaps.append(f"M03 strategies[].id mismatch: {strategy_ids} != {list(EXPECTED_STRATEGY_IDS)}")

    m06_cfg = ovr.get("monitor_config")
    if m06_cfg is None:
        with (WORKSPACE_ROOT.parent / "M06_Monitor" / "monitor_config.json").open("r", encoding="utf-8") as f:
            m06_cfg = json.load(f)
    m06_intervals = m06_cfg.get("monitoring", {}).get("strategy_default_intervals_minutes", {})
    if not expected_set.issubset(set(m06_intervals.keys())):
        gaps.append(f"M06 strategy_default_intervals_minutes missing: {sorted(expected_set - set(m06_intervals.keys()))}")

    from m04_core.models import ExecutionConfig, VALID_DATA_ORIGINS as M04_ORIGINS
    from m05_core import config as m05_cfg
    import common as m06_common

    m05_units = ovr.get("m05_strategy_units", m05_cfg.BASE_STRATEGY_UNITS_KRW)
    if not expected_set.issubset(set(m05_units.keys())):
        gaps.append(f"M05 BASE_STRATEGY_UNITS_KRW missing: {sorted(expected_set - set(m05_units.keys()))}")
    for sid, amt in m05_units.items():
        if float(amt) < 100_000:
            gaps.append(f"M05 unit mismatch for {sid}: expected KRW >= 100,000, got {amt}")

    if not (M04_ORIGINS == m05_cfg.VALID_DATA_ORIGINS == m06_common.VALID_DATA_ORIGINS):
        gaps.append("data_origin enum mismatch across M04/M05/M06")

    exec_cfg = ovr.get("m04_exec_config", ExecutionConfig())
    if not (-1.0 < exec_cfg.mdd_limit_pct < 0.0):
        gaps.append(f"M04 mdd_limit_pct must be negative ratio in (-1, 0), got {exec_cfg.mdd_limit_pct}")
    if not (0.0 <= exec_cfg.fee_bps <= 1000.0 and 0.0 <= exec_cfg.sell_tax_bps <= 1000.0):
        gaps.append("M04 fee_bps/sell_tax_bps out of valid bps range [0, 1000]")
    if not (0.0 < m05_cfg.DEFAULT_CASH_BUFFER_RATIO < 1.0):
        gaps.append(f"M05 DEFAULT_CASH_BUFFER_RATIO must be ratio in (0, 1), got {m05_cfg.DEFAULT_CASH_BUFFER_RATIO}")
    if int(m06_cfg.get("benchmark", {}).get("day_count_basis", 0)) != 365:
        gaps.append("M06 benchmark.day_count_basis must be 365")

    return {
        "status": "PASS" if not gaps else "ACTION_REQUIRED",
        "checked_boundaries": ["M01", "M02", "M03", "M04", "M05", "M06"],
        "gaps": gaps,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit M03_Strategy vs M01_Scraper & M02_Analyzer contracts.")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    args = parser.parse_args()

    result = audit_contracts()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Contract Audit Status: {result['status']} ({result['checked_metrics_count']} metrics checked)")
        if result["unmapped_metrics"]:
            print("  [UNMAPPED METRICS -> Evaluate M01/M02 needs]:", result["unmapped_metrics"])
        if result["m01_gaps"]:
            print("  [NEEDS M01_Scraper UPDATE]:")
            for g in result["m01_gaps"]:
                print(f"    - {g}")
        if result["m02_gaps"]:
            print("  [NEEDS M02_Analyzer UPDATE]:")
            for g in result["m02_gaps"]:
                print(f"    - {g}")
        cross_gaps = result.get("cross_module_contract", {}).get("gaps", [])
        if cross_gaps:
            print("  [CROSS-MODULE CONTRACT GAPS (M01~M06)]:")
            for g in cross_gaps:
                print(f"    - {g}")

    if result["status"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
