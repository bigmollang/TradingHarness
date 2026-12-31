"""Unified CLI entrypoint to run any M03_Strategy skill script from the workspace root."""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = WORKSPACE_ROOT / ".agents" / "skills"
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import (
    build_sm01_input,
    build_sm02_input,
    build_sm03_input,
    build_sm04_input,
    build_sm05_input,
    build_sm06_input,
    format_report,
    load_json_or_default,
    write_strategy_report,
)

PROVIDER_BUILDERS = {
    "sm01": build_sm01_input,
    "sm02": build_sm02_input,
    "sm03": build_sm03_input,
    "sm04": build_sm04_input,
    "sm05": build_sm05_input,
    "sm06": build_sm06_input,
}

# Strategy allocation weights: higher weight on Event-Driven (SM03) & Innovation Alpha (SM06)
STRATEGY_WEIGHTS = {
    "sm01": 0.15,
    "sm02": 0.10,
    "sm03": 0.25,
    "sm04": 0.15,
    "sm05": 0.10,
    "sm06": 0.25,
}


def compute_regime_adjusted_weights(regime: str | None) -> dict[str, float]:
    """Dynamically adjust M03 strategy weights from M02 market-open recommended regime."""
    w = dict(STRATEGY_WEIGHTS)
    reg = str(regime or "SIDEWAYS").upper()
    if reg == "BULL":
        w["sm01"] += 0.06
        w["sm04"] += 0.05
        w["sm06"] += 0.04
        w["sm02"] -= 0.04
        w["sm05"] -= 0.05
        w["sm03"] -= 0.06
    elif reg == "HIGH_VOL":
        w["sm05"] += 0.09
        w["sm02"] += 0.06
        w["sm03"] += 0.03
        w["sm01"] -= 0.08
        w["sm04"] -= 0.05
        w["sm06"] -= 0.05
    elif reg == "BEAR":
        w["sm02"] += 0.10
        w["sm05"] += 0.08
        w["sm03"] += 0.02
        w["sm01"] -= 0.09
        w["sm04"] -= 0.06
        w["sm06"] -= 0.05
    clamped = {k: max(0.04, v) for k, v in w.items()}
    total = sum(clamped.values())
    return {k: round(v / total, 4) for k, v in clamped.items()}

SKILL_SCRIPTS = {
    "universal": SKILLS_ROOT / "m03-universal-rules" / "scripts" / "check_trade_rules.py",
    "sm01": SKILLS_ROOT / "sm01-directional-equity" / "scripts" / "run_sm01.py",
    "sm02": SKILLS_ROOT / "sm02-global-macro-etf" / "scripts" / "run_sm02.py",
    "sm03": SKILLS_ROOT / "sm03-event-driven" / "scripts" / "run_sm03.py",
    "sm04": SKILLS_ROOT / "sm04-systematic-quant" / "scripts" / "run_sm04.py",
    "sm05": SKILLS_ROOT / "sm05-volatility-income" / "scripts" / "run_sm05.py",
    "sm06": SKILLS_ROOT / "sm06-research-innovation-alpha" / "scripts" / "run_sm06.py",
}


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified M03_Strategy Runner")
    parser.add_argument(
        "--target",
        choices=["all", "universal", "sm01", "sm02", "sm03", "sm04", "sm05", "sm06"],
        default="all",
        help="Which strategy group to execute.",
    )
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--cap-tier", choices=["mid-small", "all"], default="mid-small", help="Cap tier for SM01/SM04 m01-m02 discovery.")
    parser.add_argument(
        "--market",
        choices=["korea", "america", "japan", "hongkong", "china", "uk", "germany", "all"],
        default="korea",
        help="Market for mid-small discovery.",
    )
    parser.add_argument("--input", help="Optional JSON input file (used when target != all).")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    targets = list(SKILL_SCRIPTS.keys()) if args.target == "all" else [args.target]
    combined: dict[str, Any] = {"strategy_weights": STRATEGY_WEIGHTS}
    for t in targets:
        mod = _load_module(f"m03_{t}", SKILL_SCRIPTS[t])
        if args.source == "m01-m02" and not args.demo and t in PROVIDER_BUILDERS:
            if t == "sm01":
                data = PROVIDER_BUILDERS[t](cap_tier=args.cap_tier, market=args.market, use_cached_discovery=True)
            elif t == "sm04":
                data = PROVIDER_BUILDERS[t](cap_tier=args.cap_tier, market=args.market)
            else:
                data = PROVIDER_BUILDERS[t]()
        elif args.input and args.target != "all" and not args.demo:
            data = load_json_or_default(args.input, mod.DEFAULT_DEMO)
        else:
            data = load_json_or_default(None, mod.DEFAULT_DEMO)
        combined[t.upper()] = mod.run(data)

    # Universal pre-open market check & reservation policy across all strategies
    m01_root = WORKSPACE_ROOT.parent / "M01_Scraper"
    if m01_root.exists() and str(m01_root) not in sys.path:
        sys.path.insert(0, str(m01_root))
    try:
        from scrapers.market_hours import check_all_markets

        combined["PRE_EXECUTION_MARKET_POLICY"] = {
            "rule": "RESERVE_WHEN_CLOSED_AND_REEVALUATE_BEFORE_EXECUTION",
            "markets": check_all_markets(),
        }
    except Exception:
        pass

    # Supply M02 global market-open outlook (all 7 markets) when available
    m02_root = WORKSPACE_ROOT.parent / "M02_Analyzer"
    if m02_root.exists() and str(m02_root) not in sys.path:
        sys.path.insert(0, str(m02_root))
    try:
        from market_open_outlook import load_latest_outlook  # type: ignore[import-not-found]

        outlook_data = load_latest_outlook(max_age_days=1)
        if outlook_data:
            global_reg = outlook_data.get("global_recommended_regime", "SIDEWAYS")
            adjusted_weights = compute_regime_adjusted_weights(global_reg)
            combined["strategy_weights"] = adjusted_weights
            combined["MARKET_OPEN_OUTLOOK"] = {
                "generated_date": outlook_data.get("generated_date"),
                "global_recommended_regime": global_reg,
                "weights_adjusted_for_regime": global_reg,
                "markets": {
                    m: {
                        "outlook": v.get("outlook"),
                        "expected_range_pct": v.get("expected_range_pct"),
                        "recommended_regime": v.get("recommended_regime"),
                        "strategy_guidance": v.get("strategy_guidance"),
                    }
                    for m, v in outlook_data.get("markets", {}).items()
                },
            }
    except Exception:
        pass

    print(format_report("M03_Strategy Execution Summary", combined, args.output))
    if not args.no_report:
        rpath = write_strategy_report(
            f"M03_Strategy_{args.target}",
            combined,
            reports_dir=args.reports_dir,
            source="demo" if args.demo else args.source,
        )
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
