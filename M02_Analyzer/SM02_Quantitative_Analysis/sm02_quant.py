"""SM02_Quantitative_Analysis: Automated Quantitative Equity Analysis Engine.

Pulls live valuation, financial statements, cash flow, and beta data from
M01_Scraper (TradingView fundamentals + Open DART full financials) and executes:
- S2M01: Financial Statements (Income, Balance Sheet, Cash Flow / FCF)
- S2M02: Relative Valuation (PER, Forward PER, PBR, PSR, EV/EBITDA, PEG, ROE-PBR)
- S2M03: Absolute Valuation (DCF with CAPM WACC + Sensitivity Matrix, S-RIM)
- S2M04: Capital Efficiency (DuPont ROE decomposition + ROIC-WACC Spread)
"""

from __future__ import annotations

import argparse
import json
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
from scrapers.global_market_scraper import fetch_tradingview_fundamentals  # noqa: E402
from scrapers.mid_small_cap_screener import scan_mid_small_caps  # noqa: E402
from scrapers.opendart_scraper import fetch_corp_codes, fetch_financials_full  # noqa: E402

_TICKER_RE = re.compile(r"^[A-Za-z0-9._:\-^=]{1,24}$")
_CORP_CODE_RE = re.compile(r"^\d{8}$")


def _validate_ticker(ticker: str) -> str:
    t = ticker.strip()
    if not _TICKER_RE.match(t):
        raise ValueError(f"Invalid ticker format: {ticker}")
    return t


def _safe_num(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _parse_dart_amount(val: Any) -> float:
    if val is None:
        return 0.0
    cleaned = str(val).replace(",", "").strip()
    if not cleaned or cleaned == "-":
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def analyze_financial_statements(fund: dict[str, Any], dart_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """S2M01: Income Statement, Balance Sheet & Cash Flow diagnostics."""
    rev = _safe_num(fund.get("total_revenue"))
    ebitda = _safe_num(fund.get("ebitda"))
    net_inc = _safe_num(fund.get("net_income"))
    fcf = _safe_num(fund.get("free_cash_flow_ttm"))
    debt = _safe_num(fund.get("total_debt"))
    cash = _safe_num(fund.get("cash_n_short_term_invest"))
    gpm = _safe_num(fund.get("gross_margin"))
    opm = _safe_num(fund.get("operating_margin"))
    npm = _safe_num(fund.get("net_margin"))
    dte = _safe_num(fund.get("debt_to_equity"))
    curr_ratio = _safe_num(fund.get("current_ratio"))

    result: dict[str, Any] = {
        "S3M01_income_statement": {
            "total_revenue": rev,
            "ebitda": ebitda,
            "net_income": net_inc,
            "gpm_pct": round(gpm, 2),
            "opm_pct": round(opm, 2),
            "npm_pct": round(npm, 2),
            "eps_diluted_ttm": fund.get("earnings_per_share_diluted_ttm"),
        },
        "S3M02_balance_sheet": {
            "total_debt": debt,
            "cash_and_short_term_invest": cash,
            "net_debt": round(debt - cash, 2),
            "debt_to_equity": round(dte, 3),
            "current_ratio": round(curr_ratio, 2),
            "liquidity_health": "Healthy" if curr_ratio >= 1.5 else ("Adequate" if curr_ratio >= 1.0 else "Tight"),
        },
        "S3M03_cash_flow": {
            "free_cash_flow_ttm": fcf,
            "fcf_margin_pct": round((fcf / rev) * 100, 2) if rev > 0 else None,
            "fcf_to_net_income": round(fcf / net_inc, 2) if net_inc > 0 else None,
        },
    }

    if dart_rows:
        ocf = 0.0
        capex = 0.0
        op_profit = 0.0
        for row in dart_rows:
            acct = row.get("account_nm", "")
            amt = _parse_dart_amount(row.get("thstrm_amount"))
            if "영업활동" in acct and "현금흐름" in acct:
                ocf = amt
            elif "유형자산의 취득" in acct:
                capex = abs(amt)
            elif acct in ("영업이익", "영업이익(손실)"):
                op_profit = amt
        result["opendart_cash_flow_check"] = {
            "operating_profit": op_profit,
            "operating_cash_flow_ocf": ocf,
            "capex_tangible": capex,
            "dart_fcf_ocf_minus_capex": ocf - capex,
            "ocf_to_op_ratio": round(ocf / op_profit, 2) if op_profit else None,
        }
    return result


def analyze_relative_valuation(fund: dict[str, Any], growth_pct: float = 15.0) -> dict[str, Any]:
    """S2M02: Earnings, Asset & Sales Multiples."""
    close = _safe_num(fund.get("close"))
    per = _safe_num(fund.get("price_earnings_ttm"))
    pbr = _safe_num(fund.get("price_book_fq"))
    psr = _safe_num(fund.get("price_sales_ratio"))
    ev_ebitda = _safe_num(fund.get("enterprise_value_ebitda_ttm"))
    roe = _safe_num(fund.get("return_on_equity"))
    eps_fwd = _safe_num(fund.get("earnings_per_share_forecast_next_fq"))

    fwd_per = round(close / (eps_fwd * 4), 2) if close > 0 and eps_fwd > 0 else None
    peg = round(per / growth_pct, 2) if per > 0 and growth_pct > 0 else None

    return {
        "S3M01_earnings_multiples": {
            "trailing_per": round(per, 2),
            "annualized_forward_per_est": fwd_per,
            "ev_ebitda_ttm": round(ev_ebitda, 2),
            "peg_ratio": peg,
            "peg_signal": "Undervalued (<1.0)" if (peg and peg < 1.0) else ("Fair/Growth" if (peg and peg <= 1.8) else "Rich/Check"),
        },
        "S3M02_asset_sales_multiples": {
            "pbr": round(pbr, 2),
            "psr": round(psr, 2),
            "roe_pct": round(roe, 2),
            "roe_to_pbr_ratio": round(roe / pbr, 2) if pbr > 0 else None,
        },
    }


def analyze_dcf_and_rim(
    fund: dict[str, Any],
    rf: float = 0.04,
    erp: float = 0.055,
    fcf_growth: float = 0.10,
    terminal_g: float = 0.025,
    ke_override: float | None = None,
) -> dict[str, Any]:
    """S2M03: Absolute Valuation (5Y DCF + Bull/Base/Bear Sensitivity + S-RIM)."""
    close = _safe_num(fund.get("close"))
    mcap = _safe_num(fund.get("market_cap_basic"))
    shares = _safe_num(fund.get("total_shares_outstanding"))
    fcf = _safe_num(fund.get("free_cash_flow_ttm"))
    debt = _safe_num(fund.get("total_debt"))
    cash = _safe_num(fund.get("cash_n_short_term_invest"))
    beta = _safe_num(fund.get("beta_1_year"), 1.0)
    pbr = _safe_num(fund.get("price_book_fq"))
    roe = _safe_num(fund.get("return_on_equity")) / 100.0

    ke = ke_override if ke_override is not None else max(0.06, min(0.16, rf + beta * erp))
    kd_after_tax = 0.045 * 0.75
    total_cap = mcap + debt
    wacc = (mcap / total_cap) * ke + (debt / total_cap) * kd_after_tax if total_cap > 0 else ke
    wacc = max(wacc, terminal_g + 0.02)

    def _run_dcf(g_rate: float, disc_rate: float, t_g: float) -> float | None:
        if fcf <= 0 or shares <= 0 or disc_rate <= t_g:
            return None
        pv_fcf = sum((fcf * ((1 + g_rate) ** yr)) / ((1 + disc_rate) ** yr) for yr in range(1, 6))
        fcf_5 = fcf * ((1 + g_rate) ** 5)
        tv = (fcf_5 * (1 + t_g)) / (disc_rate - t_g)
        pv_tv = tv / ((1 + disc_rate) ** 5)
        ev = pv_fcf + pv_tv
        eq_val = ev + cash - debt
        return round(eq_val / shares, 2)

    base_iv = _run_dcf(fcf_growth, wacc, terminal_g)
    bull_iv = _run_dcf(fcf_growth + 0.03, max(0.05, wacc - 0.01), terminal_g + 0.005)
    bear_iv = _run_dcf(max(0.0, fcf_growth - 0.03), wacc + 0.01, max(0.01, terminal_g - 0.005))

    margin_of_safety = round(((base_iv - close) / base_iv) * 100, 2) if (base_iv and base_iv > 0 and close > 0) else None

    # S-RIM: BPS * (1 + (ROE - Ke) / Ke)
    bps = (close / pbr) if (close > 0 and pbr > 0) else None
    srim_fair = round(bps * (roe / ke), 2) if (bps and ke > 0 and roe > 0) else None

    return {
        "S3M01_dcf": {
            "current_price": close,
            "beta": round(beta, 2),
            "cost_of_equity_ke_pct": round(ke * 100, 2),
            "wacc_pct": round(wacc * 100, 2),
            "fcf_growth_assumption_pct": round(fcf_growth * 100, 2),
            "terminal_growth_pct": round(terminal_g * 100, 2),
            "intrinsic_value_base": base_iv,
            "sensitivity_matrix": {"bull": bull_iv, "base": base_iv, "bear": bear_iv},
            "margin_of_safety_pct": margin_of_safety,
            "safety_margin_pass_20pct": (margin_of_safety is not None and margin_of_safety >= 20.0),
        },
        "S3M02_srim": {
            "book_value_per_share_bps": round(bps, 2) if bps else None,
            "roe_pct": round(roe * 100, 2),
            "srim_fair_value": srim_fair,
        },
    }


def analyze_capital_efficiency(fund: dict[str, Any], wacc_pct: float) -> dict[str, Any]:
    """S2M04: DuPont ROE Decomposition & ROIC-WACC Spread."""
    roe = _safe_num(fund.get("return_on_equity"))
    roa = _safe_num(fund.get("return_on_assets"))
    roic = _safe_num(fund.get("return_on_invested_capital"))
    npm = _safe_num(fund.get("net_margin"))
    dte = _safe_num(fund.get("debt_to_equity"))
    equity_mult = round(1.0 + dte, 2)
    implied_asset_turnover = round(roa / npm, 2) if npm > 0 else None

    return {
        "roe_pct": round(roe, 2),
        "roa_pct": round(roa, 2),
        "roic_pct": round(roic, 2),
        "wacc_pct": round(wacc_pct, 2),
        "roic_minus_wacc_spread_pct": round(roic - wacc_pct, 2),
        "value_creation_verdict": "Value Creator (ROIC > WACC)" if roic > wacc_pct else "Value Neutral/Destroyer",
        "dupont_decomposition": {
            "net_margin_pct": round(npm, 2),
            "implied_asset_turnover": implied_asset_turnover,
            "equity_multiplier_leverage": equity_mult,
        },
    }


def _write_sm02_report(payload: dict[str, Any], fund: dict[str, Any], mode: str, has_dart: bool) -> Path:
    s1 = payload.get("S2M01_financial_statements") or analyze_financial_statements(fund)
    s2 = payload.get("S2M02_relative_valuation") or analyze_relative_valuation(fund)
    s3 = payload.get("S2M03_absolute_valuation") or analyze_dcf_and_rim(fund)
    s4 = payload.get("S2M04_capital_efficiency") or analyze_capital_efficiency(fund, s3["S3M01_dcf"]["wacc_pct"])

    dcf = s3["S3M01_dcf"]
    mos = dcf.get("margin_of_safety_pct")
    roic_spread = s4.get("roic_minus_wacc_spread_pct", 0.0)
    peg = s2["S3M01_earnings_multiples"].get("peg_ratio")

    if (mos is not None and mos >= 20) or (roic_spread > 10 and peg is not None and peg < 1.2):
        rating = "BUY (매수 검토 — 가치창출·성장성 우위)"
    elif roic_spread > 0:
        rating = "HOLD (중립 — 펀더멘털 양호하나 안전마진 점검)"
    else:
        rating = "CAUTION (주의 — 자본비용 대비 수익성 점검 필요)"

    ccy = payload.get("currency") or ""
    bottom_line = (
        f"{payload.get('name')} ({payload.get('ticker')})의 ROIC-WACC 스프레드는 {roic_spread:+.2f}%p이며, "
        f"Trailing PER {s2['S3M01_earnings_multiples']['trailing_per']}배, "
        f"DCF Base 내재가치는 {dcf['intrinsic_value_base']} {ccy} (안전마진 {mos}%)로 산출되었습니다."
    )

    tear_sheet = {
        "현재가": f"{dcf['current_price']} {ccy}",
        "DCF 내재가치 (Bull / Base / Bear)": (
            f"{dcf['sensitivity_matrix']['bull']} / {dcf['intrinsic_value_base']} / {dcf['sensitivity_matrix']['bear']} {ccy}"
        ),
        "S-RIM 적정가": f"{s3['S3M02_srim']['srim_fair_value']} {ccy}",
        "안전마진 (Margin of Safety)": f"{mos}% ({'충족' if dcf['safety_margin_pass_20pct'] else '20% 미만'})",
        "Trailing / Forward PER": f"{s2['S3M01_earnings_multiples']['trailing_per']}x / {s2['S3M01_earnings_multiples']['annualized_forward_per_est']}x",
        "EV/EBITDA / PEG": f"{s2['S3M01_earnings_multiples']['ev_ebitda_ttm']}x / {peg}",
        "PBR / ROE": f"{s2['S3M02_asset_sales_multiples']['pbr']}x / {s4['roe_pct']}%",
        "GPM / OPM / FCF마진": f"{s1['S3M01_income_statement']['gpm_pct']}% / {s1['S3M01_income_statement']['opm_pct']}% / {s1['S3M03_cash_flow']['fcf_margin_pct']}%",
        "ROIC vs WACC 스프레드": f"{s4['roic_pct']}% vs {s4['wacc_pct']}% ({roic_spread:+.2f}%p)",
    }

    pillars = [
        f"수익성 및 현금창출력: OPM {s1['S3M01_income_statement']['opm_pct']}%, FCF {_fmt_num(s1['S3M03_cash_flow']['free_cash_flow_ttm'], ' ' + ccy)} (FCF/순이익 {s1['S3M03_cash_flow']['fcf_to_net_income']}x)",
        f"자본효율성: {s4['value_creation_verdict']} — ROIC {s4['roic_pct']}%로 WACC {s4['wacc_pct']}%를 상회",
        f"상대가치 매력도: PEG {peg} ({s2['S3M01_earnings_multiples']['peg_signal']}), ROE/PBR 비율 {s2['S3M02_asset_sales_multiples']['roe_to_pbr_ratio']}",
    ]
    risks = [
        f"밸류에이션 안전마진 리스크: 현재가 대비 DCF Base 안전마진 {mos}% (Bear 시나리오 {dcf['sensitivity_matrix']['bear']} {ccy})",
        f"할인율 민감도: Beta {dcf['beta']} 반영 시 CAPM 자기자본비용 {dcf['cost_of_equity_ke_pct']}%, WACC {dcf['wacc_pct']}%",
        f"재무유동성 점검: 부채비율(D/E) {s1['S3M02_balance_sheet']['debt_to_equity']}, 유동비율 {s1['S3M02_balance_sheet']['current_ratio']} ({s1['S3M02_balance_sheet']['liquidity_health']})",
    ]

    techniques = [
        f"S2M01 재무제표 분석 (손익·재무상태·FCF)" if mode in ("all", "statements") else None,
        f"S2M02 상대가치 평가 (PER/EV-EBITDA/PEG/PBR-ROE)" if mode in ("all", "multiples") else None,
        f"S2M03 절대가치 평가 (5년 DCF + CAPM WACC + S-RIM)" if mode in ("all", "dcf", "rim") else None,
        f"S2M04 자본효율성 (듀퐁 ROE 분해 + ROIC-WACC 스프레드)" if mode in ("all", "dupont") else None,
    ]
    sources = ["M01_Scraper: global_market_scraper.py fundamentals (TradingView Scanner)"]
    if has_dart:
        sources.append("M01_Scraper: opendart_scraper.py financials-full (Open DART 연결재무제표)")

    ref_summary = [
        f"매출액 {_fmt_num(s1['S3M01_income_statement']['total_revenue'])}, EBITDA {_fmt_num(s1['S3M01_income_statement']['ebitda'])}, 순이익 {_fmt_num(s1['S3M01_income_statement']['net_income'])}",
        f"총차입금 {_fmt_num(s1['S3M02_balance_sheet']['total_debt'])}, 순차입금 {_fmt_num(s1['S3M02_balance_sheet']['net_debt'])}",
        f"듀퐁 분해: 순이익률 {s4['dupont_decomposition']['net_margin_pct']}% × 자산회전율 {s4['dupont_decomposition']['implied_asset_turnover']} × 레버리지 {s4['dupont_decomposition']['equity_multiplier_leverage']}",
    ]
    rationale = [
        f"이익의 질: FCF/순이익 비율이 {s1['S3M03_cash_flow']['fcf_to_net_income']}배로 회계상 이익의 현금 전환력을 확인.",
        f"자본배분 효율: ROIC({s4['roic_pct']}%) - WACC({s4['wacc_pct']}%) = {roic_spread:+.2f}%p로 초과이윤 창출 구간 판별.",
        f"밸류에이션 교차검증: 상대가치 PEG({peg})와 절대가치 DCF({dcf['intrinsic_value_base']})/S-RIM({s3['S3M02_srim']['srim_fair_value']})을 병행 비교.",
    ]
    cot = [
        f"[데이터 수집] M01_Scraper를 통해 {payload.get('ticker')}의 최신 재무·멀티플·베타·현금흐름 원본을 확보했습니다.",
        f"[재무 건전성 진단] GPM {s1['S3M01_income_statement']['gpm_pct']}%·OPM {s1['S3M01_income_statement']['opm_pct']}% 및 유동비율 {s1['S3M02_balance_sheet']['current_ratio']}로 기초 체력을 확인했습니다.",
        f"[자본효율 판별] 듀퐁 분해와 ROIC-WACC 스프레드({roic_spread:+.2f}%p)로 본업 마진 중심의 가치 창출 여부를 검증했습니다.",
        f"[가치 산출 및 민감도] CAPM WACC {dcf['wacc_pct']}%를 적용한 DCF(Base {dcf['intrinsic_value_base']})와 Bull/Bear 레인지를 도출했습니다.",
        f"[최종 결론] 상대/절대가치와 자본효율성을 종합해 '{rating}' 의견을 부여했습니다.",
    ]

    return save_analysis_report(
        module="SM02_Quantitative_Analysis",
        target=f"{payload.get('name')} ({payload.get('ticker')})",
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
        raw_payload=payload,
    )


def run_analysis(
    ticker: str,
    mode: str = "all",
    corp_code: str | None = None,
    year: str = "2025",
    growth_pct: float = 15.0,
    write_report: bool = True,
) -> dict[str, Any]:
    load_env_file(M01_ROOT / ".env")
    clean_ticker = _validate_ticker(ticker)
    rows = fetch_tradingview_fundamentals([clean_ticker])
    if not rows:
        raise RuntimeError(f"No fundamental data returned from M01_Scraper for {clean_ticker}")
    fund = rows[0]

    dart_rows = None
    if corp_code:
        if not _CORP_CODE_RE.match(corp_code.strip()):
            raise ValueError("corp_code must be an 8-digit string")
        api_key = os.environ.get("OPENDART_API_KEY", "").strip()
        if api_key:
            try:
                dart_rows = fetch_financials_full(api_key, corp_code.strip(), year)
            except Exception:
                dart_rows = None

    dcf_res = analyze_dcf_and_rim(fund, fcf_growth=growth_pct / 100.0)
    wacc_pct = dcf_res["S3M01_dcf"]["wacc_pct"]

    payload: dict[str, Any] = {
        "module": "SM02_Quantitative_Analysis",
        "ticker": fund.get("ticker"),
        "name": fund.get("description"),
        "sector": fund.get("sector"),
        "currency": fund.get("currency"),
        "data_source": "M01_Scraper (TradingView Fundamentals + Open DART)",
    }

    if mode in ("all", "statements"):
        payload["S2M01_financial_statements"] = analyze_financial_statements(fund, dart_rows)
    if mode in ("all", "multiples"):
        payload["S2M02_relative_valuation"] = analyze_relative_valuation(fund, growth_pct=growth_pct)
    if mode in ("all", "dcf", "rim"):
        payload["S2M03_absolute_valuation"] = dcf_res
    if mode in ("all", "dupont"):
        payload["S2M04_capital_efficiency"] = analyze_capital_efficiency(fund, wacc_pct)
    if write_report:
        rpath = _write_sm02_report(payload, fund, mode, has_dart=bool(dart_rows))
        payload["report_path"] = str(rpath)
    return payload


def screen_mid_small_cap_candidates(
    market: str = "korea",
    min_market_cap: float | None = None,
    max_market_cap: float | None = None,
    min_adtv: float | None = None,
    limit: int = 15,
    sm03_signals: dict[str, float] | None = None,
    sm06_signals: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Discover & score Mid/Small-Cap equities using Stat Trend, Price Trend, SM03 & SM06.

    Weighting:
    - SM03 (Event-Driven / Leading Indicators): 25%
    - SM06 (R&D Funding / Papers / Roadmap Bottleneck): 25%
    - Stat Trend + Price Trend (Fundamental acceleration & price confirmation): 30%
    - Static Valuation / Quality Snapshot: 20%
    """
    rows = scan_mid_small_caps(
        market=market,
        min_market_cap=min_market_cap,
        max_market_cap=max_market_cap,
        min_adtv=min_adtv,
        limit=limit,
    )
    sm03_map = sm03_signals or {}
    sm06_map = sm06_signals or {}
    candidates: list[dict[str, Any]] = []
    for r in rows:
        ticker = r.get("ticker", "")
        price = _safe_num(r.get("close"))
        per = _safe_num(r.get("price_earnings_ttm"), 25.0)
        pbr = _safe_num(r.get("price_book_fq"), 2.0)
        ev_ebitda = _safe_num(r.get("enterprise_value_ebitda_ttm"), 10.0)
        roe = _safe_num(r.get("return_on_equity"))
        roic = _safe_num(r.get("return_on_invested_capital"))
        gpm = _safe_num(r.get("gross_margin"))
        eps_g_ttm = _safe_num(r.get("earnings_per_share_diluted_yoy_growth_ttm"), 0.0)
        eps_g_fq = _safe_num(r.get("earnings_per_share_diluted_yoy_growth_fq"), eps_g_ttm)
        rev_g_ttm = _safe_num(r.get("total_revenue_yoy_growth_ttm"), 0.0)
        rev_g_fq = _safe_num(r.get("total_revenue_yoy_growth_fq"), rev_g_ttm)
        wacc_pct = 9.5

        # 1. Static Valuation & Quality Snapshot (normalized 0..100, 20% weight)
        static_raw = (roe * 0.4 + roic * 0.4 + gpm * 0.2) + max(0.0, 25.0 - per) + max(0.0, 12.0 - ev_ebitda)
        static_score = max(0.0, min(100.0, static_raw * 1.4))

        # 2. Stat Trend Score (0..100): EPS/Rev acceleration + operating leverage
        eps_accel = eps_g_fq - eps_g_ttm
        rev_accel = rev_g_fq - rev_g_ttm
        op_leverage_bonus = 12.0 if (eps_g_fq > rev_g_fq and eps_g_fq > 0) else 0.0
        stat_trend_score = max(0.0, min(100.0, 50.0 + eps_accel * 1.2 + rev_accel * 1.0 + op_leverage_bonus))

        # 3. Price Trend Score (0..100): MA alignment + non-overextended inflection
        sma50 = _safe_num(r.get("SMA50"), price)
        sma200 = _safe_num(r.get("SMA200"), price)
        perf_1m = _safe_num(r.get("Perf.1M"), 0.0)
        perf_3m = _safe_num(r.get("Perf.3M"), 0.0)
        perf_6m = _safe_num(r.get("Perf.6M"), 0.0)
        ma_pts = 20.0 if (price > sma50 > sma200) else (10.0 if price > sma200 else -15.0)
        mom_pts = max(-15.0, min(20.0, perf_1m * 0.8 + perf_3m * 0.4))
        overext_penalty = -15.0 if perf_6m > 80.0 else 0.0
        price_trend_score = max(0.0, min(100.0, 50.0 + ma_pts + mom_pts + overext_penalty))

        trend_composite = 0.5 * stat_trend_score + 0.5 * price_trend_score

        # 4. SM03 (25%) & SM06 (25%) Alpha Scores
        sm03_score = max(0.0, min(100.0, _safe_num(sm03_map.get(ticker), 50.0)))
        sm06_score = max(0.0, min(100.0, _safe_num(sm06_map.get(ticker), 50.0)))

        # Dynamic Intrinsic Value: adjusts multiple for Stat Trend acceleration
        trend_mult_adj = max(-3.0, min(5.0, eps_accel * 0.15))
        fair_mult = 12.0 + max(0.0, roic - wacc_pct) * 0.4 + trend_mult_adj
        intrinsic = price * (fair_mult / per) if (price > 0 and per > 0) else price

        total_score = (
            0.20 * static_score
            + 0.30 * trend_composite
            + 0.25 * sm03_score
            + 0.25 * sm06_score
        )

        candidates.append(
            {
                "ticker": ticker,
                "name": r.get("description") or r.get("name"),
                "sector": r.get("sector"),
                "market_cap": _safe_num(r.get("market_cap_basic")),
                "adtv": _safe_num(r.get("adtv")),
                "price": price,
                "intrinsic_value": round(intrinsic, 2),
                "per": round(per, 2),
                "pbr": round(pbr, 2),
                "ev_ebitda": round(ev_ebitda, 2),
                "roe_pct": round(roe, 2),
                "roic_pct": round(roic, 2),
                "wacc_pct": wacc_pct,
                "gpm_pct": round(gpm, 2),
                "debt_ratio_pct": round(_safe_num(r.get("debt_to_equity")) * 100.0, 2),
                "eps_growth_pct": round(eps_g_fq, 2),
                "eps_accel_pct": round(eps_accel, 2),
                "rev_growth_yoy_pct": round(rev_g_fq, 2),
                "rev_accel_pct": round(rev_accel, 2),
                "ret_3m_pct": round(perf_3m, 2),
                "ret_6m_pct": round(perf_6m, 2),
                "vol_20d_pct": round(_safe_num(r.get("Volatility.M")), 2),
                "static_score": round(static_score, 2),
                "stat_trend_score": round(stat_trend_score, 2),
                "price_trend_score": round(price_trend_score, 2),
                "sm03_score": round(sm03_score, 2),
                "sm06_score": round(sm06_score, 2),
                "discovery_score": round(total_score, 2),
            }
        )
    candidates.sort(key=lambda x: x["discovery_score"], reverse=True)
    return {
        "module": "SM02_Quantitative_Analysis.mid_small_cap_discovery",
        "market": market,
        "weights": {"SM03": 0.25, "SM06": 0.25, "stat_and_price_trend": 0.30, "static_stat": 0.20},
        "count": len(candidates),
        "candidates": candidates,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="SM02 Quantitative Analysis CLI (powered by M01_Scraper)")
    parser.add_argument("--ticker", required=True, help="Exchange:Symbol (e.g. NASDAQ:NVDA, KRX:005930)")
    parser.add_argument(
        "--mode",
        default="all",
        choices=["all", "statements", "multiples", "dcf", "rim", "dupont"],
        help="Analysis module to run",
    )
    parser.add_argument("--corp-code", help="Optional 8-digit Open DART corp_code for Korean stocks")
    parser.add_argument("--year", default="2025", help="Business year for Open DART (default: 2025)")
    parser.add_argument("--growth", type=float, default=12.0, help="Assumed annual growth rate %% for PEG/DCF")
    parser.add_argument("--no-report", action="store_true", help="Skip saving markdown report to reports/")
    parser.add_argument("--out", help="Optional output file path (.json)")

    args = parser.parse_args()
    result = run_analysis(
        ticker=args.ticker,
        mode=args.mode,
        corp_code=args.corp_code,
        year=args.year,
        growth_pct=args.growth,
        write_report=not args.no_report,
    )
    save_output(result, args.out)


if __name__ == "__main__":
    main()
