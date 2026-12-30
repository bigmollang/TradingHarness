"""SM02 Global Macro ETF Strategy Runner (S2M01, S2M02, S2M03)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import build_sm02_input, format_report, load_json_or_default, write_strategy_report

REGIME_ALLOCATIONS: dict[str, dict[str, float]] = {
    "GOLDILOCKS": {"SPY": 0.45, "TLT": 0.25, "SGOV": 0.15, "GLD": 0.10, "DBC": 0.05},
    "REFLATION": {"SPY": 0.35, "TIP": 0.20, "DBC": 0.25, "GLD": 0.15, "SGOV": 0.05},
    "STAGFLATION": {"TIP": 0.30, "GLD": 0.30, "DBC": 0.20, "SGOV": 0.15, "SPY": 0.05},
    "DEFLATION": {"TLT": 0.45, "SGOV": 0.30, "GLD": 0.15, "SPY": 0.10, "DBC": 0.00},
}

DEFAULT_DEMO: dict[str, Any] = {
    "s2m01_macro": {
        "growth_trend": "DOWN",  # UP or DOWN (e.g., OECD CLI YoY)
        "inflation_trend": "UP",  # UP or DOWN (e.g., CPI/PCE YoY)
        "real_rate_pct": 1.8,
        "yield_curve_10y_2y_bps": 25.0,
        "rebalance_threshold_pct": 5.0,
        "current_weights": {"SPY": 0.30, "TLT": 0.20, "TIP": 0.10, "GLD": 0.15, "DBC": 0.10, "SGOV": 0.15},
    },
    "s2m02_themes": [
        {
            "theme": "Power Grid & Transformers",
            "etf": "GRID",
            "hs_export_yoy_pct": 38.5,
            "country_gdp_yoy_pct": 2.6,
            "gross_margin_change_bps": 240,
        },
        {
            "theme": "India Industrialization",
            "etf": "INDA",
            "hs_export_yoy_pct": 12.0,
            "country_gdp_yoy_pct": 6.8,
            "gross_margin_change_bps": 80,
        },
    ],
    "s2m03_fx": {
        "usd_krw": 1435.0,
        "usd_krw_5y_percentile": 92.0,
        "kr_us_rate_spread_bps": -150.0,
        "dxy": 106.5,
    },
}


def run_s2m01_all_weather(data: dict[str, Any]) -> dict[str, Any]:
    """S2M01: Classify Growth x Inflation regime and compute All-Weather rebalance trades."""
    m = data.get("s2m01_macro", {})
    g = str(m.get("growth_trend", "UP")).upper()
    inf = str(m.get("inflation_trend", "DOWN")).upper()

    if g == "UP" and inf == "DOWN":
        regime = "GOLDILOCKS"
    elif g == "UP" and inf == "UP":
        regime = "REFLATION"
    elif g == "DOWN" and inf == "UP":
        regime = "STAGFLATION"
    else:
        regime = "DEFLATION"

    targets = REGIME_ALLOCATIONS[regime]
    current = m.get("current_weights", {})
    threshold = float(m.get("rebalance_threshold_pct", 5.0))

    all_assets = sorted(set(targets) | set(current))
    diffs = []
    rebalance_needed = False
    for asset in all_assets:
        tgt = targets.get(asset, 0.0) * 100.0
        cur = float(current.get(asset, 0.0)) * 100.0
        diff = tgt - cur
        if abs(diff) >= threshold:
            rebalance_needed = True
        diffs.append(
            {
                "asset": asset,
                "target_pct": round(tgt, 2),
                "current_pct": round(cur, 2),
                "delta_pct": round(diff, 2),
            }
        )

    duration_stance = "SHORT_DURATION (SGOV/SHY)" if float(m.get("real_rate_pct", 0)) > 1.5 and inf == "UP" else "BARBELL_OR_LONG (TLT/EDV)"
    return {
        "strategy": "S2M01_All_Weather_Allocation",
        "regime": regime,
        "duration_stance": duration_stance,
        "rebalance_needed": rebalance_needed,
        "allocations": diffs,
    }


def run_s2m02_value_chain(data: dict[str, Any]) -> dict[str, Any]:
    """S2M02: Score geopolitical & supply-chain bottleneck themes + second-order news causal chains."""
    ranked = []
    for t in data.get("s2m02_themes", []):
        score = (
            float(t["hs_export_yoy_pct"]) * 0.45
            + float(t["country_gdp_yoy_pct"]) * 3.0
            + (float(t["gross_margin_change_bps"]) / 100.0) * 5.0
        )
        ranked.append(
            {
                "theme": t["theme"],
                "etf": t["etf"],
                "composite_score": round(score, 2),
                "hs_export_yoy_pct": t["hs_export_yoy_pct"],
                "gross_margin_change_bps": t["gross_margin_change_bps"],
            }
        )
    ranked.sort(key=lambda x: x["composite_score"], reverse=True)

    causal_results = []
    for ch in data.get("s2m02_causal_chains", []):
        conv = float(ch.get("conviction_score", 70.0))
        causal_results.append(
            {
                "trigger_event": ch.get("trigger_event"),
                "beneficiary_theme": ch.get("beneficiary_theme"),
                "beneficiary_tickers": ch.get("beneficiary_tickers", []),
                "conviction_score": conv,
                "passed": conv >= 70.0,
            }
        )
    return {
        "strategy": "S2M02_Value_Chain_Geopolitical",
        "ranked_themes": ranked,
        "news_causal_chains": causal_results,
    }


def run_s2m03_fx_tactical(data: dict[str, Any]) -> dict[str, Any]:
    """S2M03: Recommend currency-hedged (H) vs unhedged ratio from USD/KRW percentile."""
    fx = data.get("s2m03_fx", {})
    pct = float(fx.get("usd_krw_5y_percentile", 50.0))
    if pct >= 85.0:
        hedge_ratio = 75.0
        stance = "HIGH_HEDGE ((H) products preferred; USD/KRW near historical highs)"
    elif pct >= 65.0:
        hedge_ratio = 50.0
        stance = "BALANCED_HEDGE (50% (H) / 50% Unhedged)"
    else:
        hedge_ratio = 0.0
        stance = "UNHEDGED (Keep USD exposure for crisis buffer)"

    return {
        "strategy": "S2M03_FX_Tactical",
        "usd_krw": fx.get("usd_krw"),
        "usd_krw_5y_percentile": pct,
        "kr_us_rate_spread_bps": fx.get("kr_us_rate_spread_bps"),
        "dxy": fx.get("dxy"),
        "recommended_hedge_ratio_pct": hedge_ratio,
        "stance": stance,
    }


def run(data: dict[str, Any], strategy: str = "all") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if strategy in ("all", "s2m01"):
        out["S2M01"] = run_s2m01_all_weather(data)
    if strategy in ("all", "s2m02"):
        out["S2M02"] = run_s2m02_value_chain(data)
    if strategy in ("all", "s2m03"):
        out["S2M03"] = run_s2m03_fx_tactical(data)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM02 Global Macro ETF strategies.")
    parser.add_argument("--strategy", choices=["all", "s2m01", "s2m02", "s2m03"], default="all")
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--fx-days", type=int, default=365, help="Lookback days for USD/KRW FX percentile.")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.source == "m01-m02" and not args.demo:
        data = build_sm02_input(fx_days=args.fx_days)
    elif args.input and not args.demo:
        data = load_json_or_default(args.input, DEFAULT_DEMO)
    else:
        data = load_json_or_default(None, DEFAULT_DEMO)
    result = run(data, args.strategy)
    print(format_report("SM02 Global Macro ETF", result, args.output))
    if not args.no_report:
        rpath = write_strategy_report("SM02_Global_Macro_ETF", result, reports_dir=args.reports_dir, source="demo" if args.demo else args.source)
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
