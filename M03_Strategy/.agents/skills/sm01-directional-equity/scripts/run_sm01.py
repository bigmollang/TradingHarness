"""SM01 Directional Equity Strategy Runner (S2M01, S2M02, S2M03)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import RiskConfig, build_sm01_input, evaluate_trade_plan, format_report, load_json_or_default, write_strategy_report

DEFAULT_DEMO: dict[str, Any] = {
    "nav": 100_000_000,
    "s2m01_universe": [
        {
            "ticker": "005930.KS",
            "name": "Samsung Electronics",
            "price": 70_000,
            "intrinsic_value": 92_000,
            "per": 11.2,
            "pbr": 1.15,
            "ev_ebitda": 5.4,
            "roe": 0.14,
            "roic": 0.13,
            "wacc": 0.085,
            "moat": "Memory & Foundry scale bottleneck",
        },
        {
            "ticker": "035420.KS",
            "name": "NAVER",
            "price": 195_000,
            "intrinsic_value": 240_000,
            "per": 18.5,
            "pbr": 1.4,
            "ev_ebitda": 9.8,
            "roe": 0.11,
            "roic": 0.10,
            "wacc": 0.08,
            "moat": "Search & Commerce ecosystem",
        },
        {
            "ticker": "VALUE_TRAP",
            "name": "Low ROE Co",
            "price": 12_000,
            "intrinsic_value": 12_500,
            "per": 7.0,
            "pbr": 0.5,
            "ev_ebitda": 4.0,
            "roe": 0.04,
            "roic": 0.04,
            "wacc": 0.09,
            "moat": "None",
        },
    ],
    "s2m02_portfolio": {
        "target_net_exposure": 0.40,
        "long_positions": [
            {"ticker": "000660.KS", "value": 35_000_000, "beta": 1.35},
            {"ticker": "005380.KS", "value": 25_000_000, "beta": 0.95},
        ],
        "inverse_etf": {"ticker": "114800.KS", "beta": -1.0},
        "pair_rotation": {
            "leader": {"ticker": "000660.KS", "ret_3m_pct": 24.0, "corr": 0.86},
            "laggard": {"ticker": "005930.KS", "ret_3m_pct": 6.0, "corr": 0.86},
        },
    },
    "s2m03_universe": [
        {
            "ticker": "NVDA",
            "price": 135.0,
            "per": 32.0,
            "eps_growth_pct": 40.0,
            "eps_rev_1m_pct": 4.2,
            "eps_rev_3m_pct": 11.5,
            "rev_growth_yoy_pct": 55.0,
            "earnings_surprise_pct": 8.4,
        },
        {
            "ticker": "SLOW_GROWTH",
            "price": 50.0,
            "per": 24.0,
            "eps_growth_pct": 12.0,
            "eps_rev_1m_pct": -1.0,
            "eps_rev_3m_pct": 0.5,
            "rev_growth_yoy_pct": 6.0,
            "earnings_surprise_pct": 0.5,
        },
    ],
}


def run_s2m01_value_quality(data: dict[str, Any]) -> dict[str, Any]:
    """S2M01: Screen Value & Quality candidates with positive ROIC-WACC spread and Margin of Safety."""
    nav = float(data.get("nav", 100_000_000))
    cfg = RiskConfig(nav=nav)
    candidates = []
    for item in data.get("s2m01_universe", []):
        price = float(item["price"])
        intrinsic = float(item["intrinsic_value"])
        mos_pct = ((intrinsic - price) / intrinsic) * 100.0 if intrinsic > 0 else 0.0
        roic_wacc_spread = (float(item["roic"]) - float(item["wacc"])) * 100.0
        bottleneck_bonus = 10.0 if item.get("roadmap_bottleneck_essential") else 0.0
        passed = (
            roic_wacc_spread > 0.0
            and float(item["roe"]) >= 0.10
            and mos_pct >= 15.0
            and float(item["per"]) <= 25.0
        )
        if "discovery_score" in item:
            # Trend + SM03/SM06 weighted score when sourced from dynamic discovery
            score = float(item["discovery_score"]) + bottleneck_bonus
        else:
            score = mos_pct * 0.5 + roic_wacc_spread * 3.0 + (float(item["roe"]) * 100.0) * 0.5 + bottleneck_bonus
        trade_eval = evaluate_trade_plan(
            ticker=item["ticker"],
            entry_price=price,
            target_price=intrinsic,
            stop_price=price * 0.88,
            config=cfg,
        )
        candidates.append(
            {
                "ticker": item["ticker"],
                "passed": passed,
                "score": round(score, 2),
                "margin_of_safety_pct": round(mos_pct, 2),
                "roic_wacc_spread_pct": round(roic_wacc_spread, 2),
                "per": item["per"],
                "pbr": item["pbr"],
                "ev_ebitda": item["ev_ebitda"],
                "recommended_shares": trade_eval["sizing"]["shares"] if passed else 0,
            }
        )
    candidates.sort(key=lambda x: x["score"], reverse=True)
    return {"strategy": "S2M01_Value_Quality_Long", "candidates": candidates}


def run_s2m02_long_inverse_hedge(data: dict[str, Any]) -> dict[str, Any]:
    """S2M02: Compute beta-neutral/target-net-exposure inverse ETF hedge and pair rotation."""
    nav = float(data.get("nav", 100_000_000))
    port = data.get("s2m02_portfolio", {})
    longs = port.get("long_positions", [])
    long_value = sum(float(p["value"]) for p in longs)
    beta_dollars = sum(float(p["value"]) * float(p["beta"]) for p in longs)
    weighted_beta = beta_dollars / long_value if long_value > 0 else 0.0

    target_net_exp = float(port.get("target_net_exposure", 0.40))
    inv_beta = abs(float(port.get("inverse_etf", {}).get("beta", -1.0)))
    target_beta_dollars = nav * target_net_exp
    hedge_value = max(0.0, (beta_dollars - target_beta_dollars) / inv_beta) if inv_beta > 0 else 0.0
    hedge_ratio_pct = (hedge_value / long_value) * 100.0 if long_value > 0 else 0.0
    net_exposure_pct = ((long_value - hedge_value) / nav) * 100.0

    pair = port.get("pair_rotation", {})
    rotation_signal = "HOLD"
    if pair:
        spread = float(pair["leader"]["ret_3m_pct"]) - float(pair["laggard"]["ret_3m_pct"])
        corr = float(pair["leader"]["corr"])
        if corr >= 0.75 and spread >= 10.0:
            rotation_signal = (
                f"ROTATE_TO_LAGGARD ({pair['leader']['ticker']} -> {pair['laggard']['ticker']}, "
                f"spread={spread:.1f}%, corr={corr:.2f})"
            )

    return {
        "strategy": "S2M02_Long_Inverse_Hedge",
        "long_value": round(long_value, 2),
        "portfolio_weighted_beta": round(weighted_beta, 3),
        "inverse_etf_ticker": port.get("inverse_etf", {}).get("ticker", "N/A"),
        "recommended_hedge_value": round(hedge_value, 2),
        "hedge_ratio_pct": round(hedge_ratio_pct, 2),
        "net_exposure_pct": round(net_exposure_pct, 2),
        "pair_rotation_signal": rotation_signal,
    }


def run_s2m03_garp_momentum(data: dict[str, Any]) -> dict[str, Any]:
    """S2M03: Screen GARP (PEG <= 1.0) and positive EPS revision momentum."""
    results = []
    for item in data.get("s2m03_universe", []):
        growth = float(item["eps_growth_pct"])
        peg = float(item["per"]) / growth if growth > 0 else 99.0
        passed = (
            peg <= 1.0
            and float(item["eps_rev_1m_pct"]) > 0.0
            and float(item["eps_rev_3m_pct"]) > 0.0
            and float(item["rev_growth_yoy_pct"]) >= 15.0
        )
        results.append(
            {
                "ticker": item["ticker"],
                "passed": passed,
                "peg": round(peg, 3),
                "eps_rev_1m_pct": item["eps_rev_1m_pct"],
                "eps_rev_3m_pct": item["eps_rev_3m_pct"],
                "rev_growth_yoy_pct": item["rev_growth_yoy_pct"],
                "earnings_surprise_pct": item["earnings_surprise_pct"],
            }
        )
    results.sort(key=lambda x: (not x["passed"], x["peg"]))
    return {"strategy": "S2M03_GARP_Earnings_Momentum", "candidates": results}


def run(data: dict[str, Any], strategy: str = "all") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if strategy in ("all", "s2m01"):
        out["S2M01"] = run_s2m01_value_quality(data)
    if strategy in ("all", "s2m02"):
        out["S2M02"] = run_s2m02_long_inverse_hedge(data)
    if strategy in ("all", "s2m03"):
        out["S2M03"] = run_s2m03_garp_momentum(data)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM01 Directional Equity strategies.")
    parser.add_argument("--strategy", choices=["all", "s2m01", "s2m02", "s2m03"], default="all")
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--cap-tier", choices=["mid-small", "all"], default="mid-small", help="Cap tier for m01-m02 discovery.")
    parser.add_argument("--market", choices=["korea", "america"], default="korea", help="Market for mid-small discovery.")
    parser.add_argument("--tickers", help="Comma-separated tickers for m01-m02 (e.g. KRX:005930,NASDAQ:NVDA).")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.source == "m01-m02" and not args.demo:
        t_list = [t.strip() for t in args.tickers.split(",") if t.strip()] if args.tickers else None
        data = build_sm01_input(tickers=t_list, cap_tier=args.cap_tier, market=args.market)
    elif args.input and not args.demo:
        data = load_json_or_default(args.input, DEFAULT_DEMO)
    else:
        data = load_json_or_default(None, DEFAULT_DEMO)
    result = run(data, args.strategy)
    print(format_report("SM01 Directional Equity", result, args.output))
    if not args.no_report:
        rpath = write_strategy_report("SM01_Directional_Equity", result, reports_dir=args.reports_dir, source="demo" if args.demo else args.source)
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
