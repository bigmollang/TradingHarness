"""CLI script to evaluate a trade plan against Universal_Investment_Rules.md."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import RiskConfig, evaluate_trade_plan, format_report, load_json_or_default, write_strategy_report

DEFAULT_DEMO = {
    "nav": 100_000_000,
    "max_risk_pct": 0.01,
    "mdd_limit_pct": -0.15,
    "current_drawdown_pct": -0.04,
    "trades": [
        {
            "ticker": "005930.KS",
            "entry_price": 70_000,
            "target_price": 82_000,
            "stop_price": 65_000,
            "atr_value": 1_800,
            "adtv": 800_000_000_000,
        },
        {
            "ticker": "SMALL_ILLIQUID",
            "entry_price": 10_000,
            "target_price": 10_500,
            "stop_price": 9_000,
            "adtv": 50_000_000,
        },
    ],
}


def run(data: dict) -> dict:
    cfg = RiskConfig(
        nav=float(data.get("nav", 100_000_000)),
        max_risk_pct=float(data.get("max_risk_pct", 0.01)),
        mdd_limit_pct=float(data.get("mdd_limit_pct", -0.15)),
        fee_bps=float(data.get("fee_bps", 1.5)),
        tax_bps=float(data.get("tax_bps", 18.0)),
        slippage_bps=float(data.get("slippage_bps", 10.0)),
        max_adtv_pct=float(data.get("max_adtv_pct", 0.05)),
        min_rr_ratio=float(data.get("min_rr_ratio", 1.5)),
    )
    dd = float(data.get("current_drawdown_pct", 0.0))
    results = [
        evaluate_trade_plan(
            ticker=t["ticker"],
            entry_price=float(t["entry_price"]),
            target_price=float(t["target_price"]),
            stop_price=float(t["stop_price"]) if t.get("stop_price") is not None else None,
            atr_value=float(t["atr_value"]) if t.get("atr_value") is not None else None,
            adtv=float(t["adtv"]) if t.get("adtv") is not None else None,
            current_drawdown_pct=dd,
            config=cfg,
        )
        for t in data.get("trades", [])
    ]
    return {"config": cfg.__dict__, "current_drawdown_pct": dd, "evaluations": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate trades against M03 Universal Rules.")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--ticker", help="Single ticker to evaluate.")
    parser.add_argument("--entry", type=float, help="Entry price.")
    parser.add_argument("--target", type=float, help="Target price.")
    parser.add_argument("--stop", type=float, help="Stop-loss price.")
    parser.add_argument("--nav", type=float, default=100_000_000, help="Portfolio NAV.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.ticker and args.entry and args.target:
        data = {
            "nav": args.nav,
            "trades": [
                {
                    "ticker": args.ticker,
                    "entry_price": args.entry,
                    "target_price": args.target,
                    "stop_price": args.stop,
                }
            ],
        }
    else:
        data = load_json_or_default(args.input if not args.demo else None, DEFAULT_DEMO)

    report = run(data)
    print(format_report("M03 Universal Investment Rules Check", report, args.output))
    if not args.no_report:
        rpath = write_strategy_report(
            "M03_Universal_Rules",
            report,
            reports_dir=args.reports_dir,
            source="cli" if args.ticker else ("file" if args.input and not args.demo else "demo"),
        )
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
