"""SM05 Volatility & Income Strategy Runner (S2M01, S2M02)."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import build_sm05_input, format_report, load_json_or_default, realized_volatility, write_strategy_report


def _gen_vol_series(start: float, vol: float, n: int = 30) -> list[float]:
    prices = [start]
    for i in range(1, n):
        ret = (vol if i % 2 == 0 else -vol * 0.85) + 0.0005
        prices.append(round(prices[-1] * (1.0 + ret), 2))
    return prices


DEFAULT_DEMO: dict[str, Any] = {
    "s2m01_income_etfs": [
        {
            "ticker": "JEPI",
            "monthly_dist_yield_pct": 0.65,
            "total_return_1y_pct": 12.4,
            "benchmark_return_1y_pct": 18.0,
            "expense_ratio_pct": 0.35,
        },
        {
            "ticker": "JEPQ",
            "monthly_dist_yield_pct": 0.82,
            "total_return_1y_pct": 16.8,
            "benchmark_return_1y_pct": 22.0,
            "expense_ratio_pct": 0.35,
        },
        {
            "ticker": "HIGH_YIELD_EROSION",
            "monthly_dist_yield_pct": 1.25,
            "total_return_1y_pct": 2.0,
            "benchmark_return_1y_pct": 18.0,
            "expense_ratio_pct": 0.65,
        },
    ],
    "s2m02_vol_targeting": {
        "target_vol_pct": 12.0,
        "max_risk_weight": 1.0,
        "prices": _gen_vol_series(100.0, 0.012, n=35),
    },
}


def run_s2m01_covered_call(data: dict[str, Any]) -> dict[str, Any]:
    evaluated = []
    for item in data.get("s2m01_income_etfs", []):
        ann_yield = float(item["monthly_dist_yield_pct"]) * 12.0
        tr = float(item["total_return_1y_pct"])
        bench = float(item["benchmark_return_1y_pct"])
        upside_capture = (tr / bench) * 100.0 if bench > 0 else 0.0
        net_tr = tr - float(item.get("expense_ratio_pct", 0.0))
        healthy = net_tr >= ann_yield * 0.8 and upside_capture >= 55.0
        evaluated.append(
            {
                "ticker": item["ticker"],
                "annualized_dist_yield_pct": round(ann_yield, 2),
                "total_return_1y_pct": tr,
                "upside_capture_pct": round(upside_capture, 1),
                "healthy_total_return": healthy,
            }
        )
    evaluated.sort(key=lambda x: x["total_return_1y_pct"], reverse=True)
    return {"strategy": "S2M01_Covered_Call_Income", "etfs": evaluated}


def run_s2m02_vol_targeting(data: dict[str, Any], target_vol_override: float | None = None) -> dict[str, Any]:
    cfg = data.get("s2m02_vol_targeting", {})
    target_vol = target_vol_override if target_vol_override is not None else float(cfg.get("target_vol_pct", 12.0)) / 100.0
    max_w = float(cfg.get("max_risk_weight", 1.0))
    prices = cfg.get("prices", [])
    real_vol = realized_volatility(prices, window=20, annualization=252)
    if real_vol is None or real_vol <= 0:
        real_vol = target_vol
    risk_weight = min(max_w, target_vol / real_vol)
    cash_weight = max(0.0, 1.0 - risk_weight)
    return {
        "strategy": "S2M02_Volatility_Targeting",
        "target_vol_pct": round(target_vol * 100.0, 2),
        "realized_vol_20d_pct": round(real_vol * 100.0, 2),
        "risk_asset_weight_pct": round(risk_weight * 100.0, 2),
        "cash_weight_pct": round(cash_weight * 100.0, 2),
    }


def run(data: dict[str, Any], strategy: str = "all", target_vol: float | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if strategy in ("all", "s2m01"):
        out["S2M01"] = run_s2m01_covered_call(data)
    if strategy in ("all", "s2m02"):
        out["S2M02"] = run_s2m02_vol_targeting(data, target_vol_override=target_vol)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM05 Volatility & Income strategies.")
    parser.add_argument("--strategy", choices=["all", "s2m01", "s2m02"], default="all")
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--income-etfs", help="Comma-separated TradingView ETFs (e.g. AMEX:JEPI,NASDAQ:JEPQ).")
    parser.add_argument("--target-symbol", default="SPY", help="Yahoo symbol for S2M02 realized volatility.")
    parser.add_argument("--target-vol", type=float, default=None, help="Target annualized vol as decimal (e.g. 0.12).")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.source == "m01-m02" and not args.demo:
        etf_list = [e.strip() for e in args.income_etfs.split(",") if e.strip()] if args.income_etfs else None
        t_vol_pct = (args.target_vol * 100.0) if args.target_vol is not None else 12.0
        data = build_sm05_input(income_etfs=etf_list, target_symbol=args.target_symbol, target_vol_pct=t_vol_pct)
    elif args.input and not args.demo:
        data = load_json_or_default(args.input, DEFAULT_DEMO)
    else:
        data = load_json_or_default(None, DEFAULT_DEMO)
    result = run(data, args.strategy, target_vol=args.target_vol)
    print(format_report("SM05 Volatility & Income", result, args.output))
    if not args.no_report:
        rpath = write_strategy_report("SM05_Volatility_Income", result, reports_dir=args.reports_dir, source="demo" if args.demo else args.source)
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
