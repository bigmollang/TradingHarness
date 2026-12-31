"""Data & analysis adapter connecting M01_Scraper and M02_Analyzer to M03_Strategy."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
M01_ROOT = WORKSPACE_ROOT.parent / "M01_Scraper"
M02_ROOT = WORKSPACE_ROOT.parent / "M02_Analyzer"


def _ensure_paths() -> dict[str, bool]:
    """Add M01_Scraper and M02_Analyzer to sys.path if present and load .env."""
    available = {"m01": M01_ROOT.exists(), "m02": M02_ROOT.exists()}
    for p in (M01_ROOT, M02_ROOT):
        if p.exists() and str(p) not in sys.path:
            sys.path.insert(0, str(p))
    if available["m01"]:
        try:
            from scrapers.common import load_env_file

            load_env_file(M01_ROOT / ".env")
        except Exception:
            pass
    return available


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def build_sm01_input(
    tickers: list[str] | None = None,
    nav: float = 100_000_000.0,
    corp_codes: dict[str, str] | None = None,
    cap_tier: str = "mid-small",
    market: str = "korea",
    limit: int = 15,
    use_cached_discovery: bool = False,
) -> dict[str, Any]:
    """Supply SM01 inputs from M02_Analyzer (SM02/SM03/SM04) & M01_Scraper.

    When `tickers` is omitted and `cap_tier == 'mid-small'`, dynamically discovers
    mid/small-cap candidates via M02 `screen_mid_small_cap_candidates` instead of
    hardcoding mega-cap tickers.
    """
    avail = _ensure_paths()
    if not (avail["m01"] and avail["m02"]):
        raise RuntimeError(f"M01_Scraper or M02_Analyzer not found at {M01_ROOT}, {M02_ROOT}")

    from SM02_Quantitative_Analysis.sm02_quant import run_analysis, screen_mid_small_cap_candidates
    from SM03_Qualitative_Analysis.sm03_qual import run_qualitative_analysis
    from SM04_Leading_Alternative_Analysis.sm04_leading import analyze_consensus_revision
    from daily_discovery import load_latest_discovery
    from scrapers.global_market_scraper import fetch_tradingview_fundamentals

    if tickers is None and cap_tier == "mid-small":
        cached_disc = load_latest_discovery(max_age_days=1) if use_cached_discovery else None
        if market == "all":
            if cached_disc and cached_disc.get("horizons"):
                merged_cands: list[dict[str, Any]] = []
                for h_key in ("long", "medium", "short"):
                    merged_cands.extend(cached_disc["horizons"].get(h_key, []))
                disc = {"candidates": merged_cands[:limit]}
                disc_source = "M02_Analyzer (daily_discovery:horizons_top9)"
            elif cached_disc and cached_disc.get("markets"):
                merged_cands = []
                for mkt_cands in cached_disc["markets"].values():
                    merged_cands.extend(mkt_cands[: max(2, limit // max(1, len(cached_disc["markets"])))])
                disc = {"candidates": merged_cands[:limit]}
                disc_source = "M02_Analyzer (daily_discovery:all)"
            else:
                from daily_discovery import DEFAULT_MARKETS

                merged_cands = []
                per_mkt = max(2, limit // len(DEFAULT_MARKETS))
                for mkt in DEFAULT_MARKETS:
                    merged_cands.extend(screen_mid_small_cap_candidates(market=mkt, limit=per_mkt).get("candidates", []))
                disc = {"candidates": merged_cands[:limit]}
                disc_source = "M01_Scraper (mid_small_cap_screener:all) + M02_Analyzer (SM02)"
        else:
            cached_candidates = (cached_disc or {}).get("markets", {}).get(market, [])
            if cached_candidates:
                disc = {"candidates": cached_candidates[:limit]}
                disc_source = f"M02_Analyzer (daily_discovery:{market})"
            else:
                disc = screen_mid_small_cap_candidates(market=market, limit=limit)
                disc_source = f"M01_Scraper (mid_small_cap_screener:{market}) + M02_Analyzer (SM02)"
        s2m01_universe = [
            {
                "ticker": c["ticker"],
                "name": c["name"],
                "price": c["price"],
                "intrinsic_value": c["intrinsic_value"],
                "per": c["per"],
                "pbr": c["pbr"],
                "ev_ebitda": c["ev_ebitda"],
                "roe": c["roe_pct"] / 100.0,
                "roic": c["roic_pct"] / 100.0,
                "wacc": c["wacc_pct"] / 100.0,
                "moat": "Mid/Small-Cap High ROIC" if c["roic_pct"] >= 12.0 else "Standard",
                "market_cap": c["market_cap"],
                "adtv": c["adtv"],
                "stat_trend_score": c.get("stat_trend_score", 50.0),
                "price_trend_score": c.get("price_trend_score", 50.0),
                "sm03_score": c.get("sm03_score", 50.0),
                "sm06_score": c.get("sm06_score", 50.0),
                "discovery_score": c.get("discovery_score", 50.0),
            }
            for c in disc.get("candidates", [])
        ]
        s2m03_universe = [
            {
                "ticker": c["ticker"],
                "price": c["price"],
                "per": c["per"],
                "eps_growth_pct": c["eps_growth_pct"],
                "eps_rev_1m_pct": 1.5 if c["eps_growth_pct"] >= 15.0 else 0.0,
                "eps_rev_3m_pct": 2.5 if c["eps_growth_pct"] >= 15.0 else 0.0,
                "rev_growth_yoy_pct": c["rev_growth_yoy_pct"],
                "earnings_surprise_pct": 0.0,
            }
            for c in disc.get("candidates", [])
        ]
        return {
            "source": disc_source,
            "cap_tier": cap_tier,
            "nav": nav,
            "s2m01_universe": s2m01_universe,
            "s2m02_portfolio": {
                "target_net_exposure": 0.50,
                "long_positions": [
                    {"ticker": r["ticker"], "value": round(nav * 0.15, 2), "beta": 1.0}
                    for r in s2m01_universe[:3]
                ],
                "inverse_etf": {"ticker": "114800.KS" if market == "korea" else "SH", "beta": -1.0},
            },
            "s2m03_universe": s2m03_universe,
        }

    target_tickers = tickers or ["KRX:005930", "NASDAQ:NVDA"]
    corp_codes = corp_codes or {}
    s2m01_universe: list[dict[str, Any]] = []
    s2m03_universe: list[dict[str, Any]] = []

    tv_rows = fetch_tradingview_fundamentals(target_tickers)
    tv_by_ticker = {r.get("ticker", ""): r for r in tv_rows}

    for t in target_tickers:
        cc = corp_codes.get(t)
        quant = run_analysis(ticker=t, mode="all", corp_code=cc)
        qual = run_qualitative_analysis(ticker=t, corp_code=cc)
        try:
            cons = analyze_consensus_revision(ticker=t)
        except Exception:
            cons = {}
        tv = tv_by_ticker.get(t, {})

        rel = quant.get("S2M02_relative_valuation", {})
        abs_val = quant.get("S2M03_absolute_valuation", {})
        cap = quant.get("S2M04_capital_efficiency", {})
        moat_info = qual.get("S2M02_economic_moat", qual.get("S2M02", {}))

        price = _safe_float(tv.get("close"), _safe_float(abs_val.get("current_price"), 0.0))
        dcf_fair = _safe_float(abs_val.get("S3M01_dcf", {}).get("fair_value_per_share"), price)
        srim_fair = _safe_float(abs_val.get("S3M02_srim", {}).get("srim_fair_value"), price)
        intrinsic = dcf_fair if dcf_fair > 0 else srim_fair

        s2m01_universe.append(
            {
                "ticker": t,
                "name": quant.get("name") or t,
                "price": price,
                "intrinsic_value": round(intrinsic, 2),
                "per": _safe_float(rel.get("trailing_per"), _safe_float(tv.get("price_earnings_ttm"), 0.0)),
                "pbr": _safe_float(rel.get("pbr"), _safe_float(tv.get("price_book_fq"), 0.0)),
                "ev_ebitda": _safe_float(rel.get("ev_ebitda"), _safe_float(tv.get("enterprise_value_ebitda_ttm"), 0.0)),
                "roe": _safe_float(cap.get("roe_pct"), 0.0) / 100.0,
                "roic": _safe_float(cap.get("roic_pct"), 0.0) / 100.0,
                "wacc": _safe_float(cap.get("wacc_pct"), 8.5) / 100.0,
                "moat": moat_info.get("moat_rating", "Unknown"),
            }
        )

        eps_growth = _safe_float(tv.get("earnings_per_share_diluted_yoy_growth_ttm"), 12.0)
        rev_growth = _safe_float(tv.get("total_revenue_yoy_growth_ttm"), 10.0)
        eps_mom = _safe_float(cons.get("implied_eps_momentum_pct"), 1.0)
        s2m03_universe.append(
            {
                "ticker": t,
                "price": price,
                "per": _safe_float(rel.get("forward_per"), _safe_float(rel.get("trailing_per"), 15.0)),
                "eps_growth_pct": eps_growth,
                "eps_rev_1m_pct": eps_mom,
                "eps_rev_3m_pct": eps_mom,
                "rev_growth_yoy_pct": rev_growth,
                "earnings_surprise_pct": _safe_float(cons.get("target_upside_pct"), 0.0),
            }
        )

    long_positions = [
        {
            "ticker": row["ticker"],
            "value": round(nav * 0.25, 2),
            "beta": _safe_float(tv_by_ticker.get(row["ticker"], {}).get("beta_1_year"), 1.0),
            "ret_3m_pct": _safe_float(tv_by_ticker.get(row["ticker"], {}).get("Perf.3M"), 0.0),
        }
        for row in s2m01_universe[:2]
    ]
    pair_rotation = {}
    if len(long_positions) == 2:
        sorted_pair = sorted(long_positions, key=lambda x: x["ret_3m_pct"], reverse=True)
        pair_rotation = {
            "leader": {"ticker": sorted_pair[0]["ticker"], "ret_3m_pct": sorted_pair[0]["ret_3m_pct"], "corr": 0.80},
            "laggard": {"ticker": sorted_pair[1]["ticker"], "ret_3m_pct": sorted_pair[1]["ret_3m_pct"], "corr": 0.80},
        }

    return {
        "source": "M01_Scraper + M02_Analyzer (SM02/SM03/SM04)",
        "nav": nav,
        "s2m01_universe": s2m01_universe,
        "s2m02_portfolio": {
            "target_net_exposure": 0.50,
            "long_positions": long_positions,
            "inverse_etf": {"ticker": "114800.KS", "beta": -1.0},
            "pair_rotation": pair_rotation,
        },
        "s2m03_universe": s2m03_universe,
    }


def build_sm02_input(fx_days: int = 365) -> dict[str, Any]:
    """Supply SM02 Global Macro inputs from M02_Analyzer (SM05_Macro_Analysis) & M01_Scraper."""
    avail = _ensure_paths()
    if not (avail["m01"] and avail["m02"]):
        raise RuntimeError(f"M01_Scraper or M02_Analyzer not found at {M01_ROOT}, {M02_ROOT}")

    from SM05_Macro_Analysis.sm05_macro import analyze_macro_regime
    from SM06_Innovation_Causal_Analysis.sm06_innovation_causal import analyze_news_causal_chain

    macro = analyze_macro_regime(fx_days=fx_days)
    reg = macro.get("macro_regime", {})
    fx = macro.get("fx_tactical", {})
    causal = analyze_news_causal_chain("defense OR geopolitical OR supply chain")

    return {
        "source": "M01_Scraper + M02_Analyzer (SM05_Macro + SM06_Causal)",
        "s2m01_macro": {
            "growth_trend": reg.get("growth_trend", "UP"),
            "inflation_trend": reg.get("inflation_trend", "DOWN"),
            "real_rate_pct": _safe_float(reg.get("real_rate_pct"), 1.2),
            "yield_curve_10y_2y_bps": _safe_float(reg.get("yield_curve_10y_2y_bps"), 20.0),
            "rebalance_threshold_pct": 5.0,
            "current_weights": {"SPY": 0.40, "TLT": 0.25, "SGOV": 0.15, "GLD": 0.10, "DBC": 0.10},
        },
        "s2m02_themes": [
            {
                "theme": "Semiconductor & AI Supply Chain",
                "etf": "SMH",
                "hs_export_yoy_pct": 25.0,
                "country_gdp_yoy_pct": 2.5,
                "gross_margin_change_bps": 180,
            }
        ],
        "s2m02_causal_chains": causal.get("evaluated_chains", []),
        "s2m03_fx": {
            "usd_krw": _safe_float(fx.get("usd_krw"), 1400.0),
            "usd_krw_5y_percentile": _safe_float(fx.get("usd_krw_percentile"), 50.0),
            "kr_us_rate_spread_bps": _safe_float(fx.get("kr_us_rate_spread_bps"), -150.0),
            "dxy": _safe_float(fx.get("dxy"), 105.0),
        },
    }


def build_sm03_input(
    corp_codes: list[str] | None = None,
    ticker: str = "KRX:005930",
    hs_code: str = "854231",
    country: str = "US",
) -> dict[str, Any]:
    """Supply SM03 Event-Driven inputs from M02_Analyzer (SM04_Leading_Alternative_Analysis)."""
    avail = _ensure_paths()
    if not (avail["m01"] and avail["m02"]):
        raise RuntimeError(f"M01_Scraper or M02_Analyzer not found at {M01_ROOT}, {M02_ROOT}")

    from SM04_Leading_Alternative_Analysis.sm04_leading import (
        analyze_backlog_contracts,
        analyze_event_driven_signals,
        analyze_trade_asp,
    )

    spinoffs: list[dict[str, Any]] = []
    buybacks: list[dict[str, Any]] = []
    index_events: list[dict[str, Any]] = []

    cc_list = corp_codes or [None]
    for cc in cc_list:
        ev = analyze_event_driven_signals(ticker=ticker, corp_code=cc)
        if ev.get("spinoff_detected"):
            spinoffs.append(
                {
                    "ticker": ev["ticker"],
                    "days_since_listing": 5,
                    "debt_to_equity_pct": ev["debt_to_equity_pct"],
                    "core_op_margin_pct": ev["operating_margin_pct"],
                    "post_split_drop_pct": -15.0,
                    "selling_volume_ratio": 1.8,
                }
            )
        buybacks.append(
            {
                "ticker": cc or ev["ticker"],
                "trust_contract_or_cancel_filed": ev["buyback_trust_or_cancel_filed"],
                "tsr_pct": round(ev["dividend_yield_pct"] + (2.0 if ev["buyback_trust_or_cancel_filed"] else 0.0), 2),
                "cancellation_ratio_pct": 1.5 if ev["buyback_trust_or_cancel_filed"] else 0.0,
                "fcf_to_dividend_ratio": ev["fcf_to_dividend_ratio"],
            }
        )
        if ev.get("adtv", 0.0) > 0:
            index_events.append(
                {
                    "ticker": ev["ticker"],
                    "index_name": "MSCI / KOSPI200 Watch",
                    "estimated_inflow_krw": round(ev["adtv"] * 3.5, 2),
                    "adtv_krw": ev["adtv"],
                    "days_to_rebalance": 7,
                    "pre_announcement_runup_pct": 5.0,
                }
            )

    end_ym = dt.date.today().strftime("%Y%m")
    start_ym = (dt.date.today() - dt.timedelta(days=180)).strftime("%Y%m")
    trade_res = analyze_trade_asp(start_ym, end_ym, country, hs_code)
    backlog_res = analyze_backlog_contracts(ticker=ticker, corp_code=cc_list[0])
    asp_mom = _safe_float(trade_res.get("latest_asp_mom_pct"), 0.0)
    contract_cnt = int(backlog_res.get("contract_signal_count", 0))

    return {
        "source": "M01_Scraper + M02_Analyzer (SM04_Leading_Alternative_Analysis)",
        "s2m01_spinoffs": spinoffs,
        "s2m02_buybacks": buybacks,
        "s2m03_pre_earnings": [
            {
                "ticker": f"{ticker} (HS:{hs_code}->{country})",
                "hs_export_yoy_pct": 20.0 if asp_mom > 0 else 5.0,
                "asp_yoy_pct": asp_mom,
                "backlog_yoy_pct": 20.0 if contract_cnt > 0 else 5.0,
                "utilization_pct": 90.0 if contract_cnt > 0 else 80.0,
                "book_to_bill": 1.15 if (asp_mom >= 0 or contract_cnt > 0) else 0.95,
            }
        ],
        "s2m04_index_events": index_events,
    }


def build_sm04_input(
    symbols: list[str] | None = None,
    universe_tickers: list[str] | None = None,
    cap_tier: str = "mid-small",
    market: str = "korea",
    limit: int = 20,
) -> dict[str, Any]:
    """Supply SM04 Systematic Quant price series & factor data from M01_Scraper."""
    avail = _ensure_paths()
    if not avail["m01"]:
        raise RuntimeError(f"M01_Scraper not found at {M01_ROOT}")

    from scrapers.global_market_scraper import fetch_tradingview_fundamentals, fetch_yahoo_chart
    from scrapers.mid_small_cap_screener import scan_mid_small_caps

    sym_list = symbols or ["SPY", "QQQ", "EFA"]
    price_map: dict[str, list[float]] = {}
    for sym in sym_list:
        try:
            bars = fetch_yahoo_chart(sym, range_str="1y", interval="1d")
            closes = [_safe_float(b.get("close")) for b in bars if _safe_float(b.get("close")) > 0]
            if closes:
                price_map[sym] = closes
        except Exception:
            continue

    if universe_tickers is None and cap_tier == "mid-small":
        tv_rows = scan_mid_small_caps(market=market, limit=limit)
    else:
        uni_list = universe_tickers or ["NASDAQ:AAPL", "NASDAQ:NVDA", "NASDAQ:MSFT", "KRX:005930"]
        tv_rows = fetch_tradingview_fundamentals(uni_list)

    factor_uni = []
    for r in tv_rows:
        factor_uni.append(
            {
                "ticker": r.get("ticker", "UNKNOWN"),
                "per": _safe_float(r.get("price_earnings_ttm"), 20.0),
                "pbr": _safe_float(r.get("price_book_fq"), 2.0),
                "roe": _safe_float(r.get("return_on_equity"), 12.0),
                "gpm": _safe_float(r.get("gross_margin"), 30.0),
                "debt_ratio": _safe_float(r.get("debt_to_equity"), 0.5) * 100.0,
                "ret_6m": _safe_float(r.get("Perf.6M"), 10.0),
                "vol_20d": _safe_float(r.get("Volatility.M"), 20.0),
            }
        )

    return {
        "source": f"M01_Scraper (Yahoo Chart + {'Mid/Small-Cap Screener' if (universe_tickers is None and cap_tier == 'mid-small') else 'TradingView'})",
        "cap_tier": cap_tier,
        "risk_free_12m_pct": 3.5,
        "s2m01_assets": price_map,
        "s2m02_universe": factor_uni,
        "s2m03_swing_assets": price_map,
    }


def build_sm05_input(
    income_etfs: list[str] | None = None,
    target_symbol: str = "SPY",
    target_vol_pct: float = 12.0,
    benchmark_tv_ticker: str = "AMEX:SPY",
) -> dict[str, Any]:
    """Supply SM05 Volatility & Income data from M01_Scraper."""
    avail = _ensure_paths()
    if not avail["m01"]:
        raise RuntimeError(f"M01_Scraper not found at {M01_ROOT}")

    from scrapers.global_market_scraper import fetch_tradingview_fundamentals, fetch_yahoo_chart

    etf_list = income_etfs or ["AMEX:JEPI", "NASDAQ:JEPQ"]
    tv_rows = fetch_tradingview_fundamentals(etf_list + [benchmark_tv_ticker])
    bench_row = next((r for r in tv_rows if r.get("ticker") == benchmark_tv_ticker), {})
    bench_ret_1y = _safe_float(bench_row.get("Perf.Y"), 18.0)

    etfs = []
    for r in tv_rows:
        if r.get("ticker") == benchmark_tv_ticker:
            continue
        ann_div = _safe_float(r.get("dividends_yield_current"), 7.5)
        etfs.append(
            {
                "ticker": r.get("ticker", "ETF"),
                "monthly_dist_yield_pct": round(ann_div / 12.0, 3),
                "total_return_1y_pct": _safe_float(r.get("Perf.Y"), 10.0),
                "benchmark_return_1y_pct": bench_ret_1y,
                "expense_ratio_pct": 0.35,
            }
        )

    bars = fetch_yahoo_chart(target_symbol, range_str="3mo", interval="1d")
    closes = [_safe_float(b.get("close")) for b in bars if _safe_float(b.get("close")) > 0]

    return {
        "source": "M01_Scraper (TradingView + Yahoo Chart)",
        "s2m01_income_etfs": etfs,
        "s2m02_vol_targeting": {
            "target_vol_pct": target_vol_pct,
            "max_risk_weight": 1.0,
            "prices": closes,
        },
    }


def build_sm06_input(
    tech_keyword: str = "NPU",
    peer_entities: list[str] | None = None,
    paper_query: str = "tactile sensor physical AI",
) -> dict[str, Any]:
    """Supply SM06 Research & Innovation Alpha inputs from M02_Analyzer (SM06) & M01_Scraper."""
    avail = _ensure_paths()
    if not (avail["m01"] and avail["m02"]):
        raise RuntimeError(f"M01_Scraper or M02_Analyzer not found at {M01_ROOT}, {M02_ROOT}")

    from SM06_Innovation_Causal_Analysis.sm06_innovation_causal import (
        analyze_frontier_paper_beneficiaries,
        analyze_rnd_funding_dominance,
    )

    peers = peer_entities or ["SK하이닉스", "삼성전자"]
    rnd = analyze_rnd_funding_dominance(tech_keyword=tech_keyword, peer_entities=peers)
    paper = analyze_frontier_paper_beneficiaries(paper_query=paper_query)

    return {
        "source": "M01_Scraper (OpenAlex/NTIS) + M02_Analyzer (SM06_Innovation_Causal_Analysis)",
        "s2m01_rnd_dominance": rnd,
        "s2m02_paper_beneficiaries": paper.get("beneficiaries", []),
    }
