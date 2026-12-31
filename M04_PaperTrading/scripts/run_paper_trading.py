"""Unified CLI entrypoint for M04_PaperTrading."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m04_core import (
    LoopBreakpoints,
    build_all_scenarios,
    calculate_trial_cadence,
    detect_m03_changes,
    evaluate_all_strategies,
    identify_and_register_new_scenario,
    improve_strategy_walk_forward,
    load_m03_strategies,
    record_trial_run,
    render_evaluation_markdown,
    render_recursive_markdown,
    run_recursive_lifecycle,
    save_evaluation_reports,
)


def _resolve_discovery_tickers(default_tickers: list[str], use_discovery: bool) -> list[str]:
    if not use_discovery:
        return default_tickers
    m02_root = Path(__file__).resolve().parents[2] / "M02_Analyzer"
    if m02_root.exists() and str(m02_root) not in sys.path:
        sys.path.insert(0, str(m02_root))
    try:
        from daily_discovery import get_discovery_tickers  # type: ignore[import-not-found]

        discovered = get_discovery_tickers(top_n_per_market=3, max_age_days=1)
        if discovered:
            merged: list[str] = []
            for sym in discovered + default_tickers:
                if sym not in merged:
                    merged.append(sym)
            return merged
    except Exception:
        pass
    return default_tickers


def _load_market_open_outlook(use_outlook: bool) -> dict | None:
    if not use_outlook:
        return None
    m02_root = Path(__file__).resolve().parents[2] / "M02_Analyzer"
    if m02_root.exists() and str(m02_root) not in sys.path:
        sys.path.insert(0, str(m02_root))
    try:
        from market_open_outlook import load_latest_outlook  # type: ignore[import-not-found]

        data = load_latest_outlook(max_age_days=1)
        if data:
            return {
                "generated_date": data.get("generated_date"),
                "global_recommended_regime": data.get("global_recommended_regime"),
                "market_regimes": {m: v.get("recommended_regime") for m, v in data.get("markets", {}).items()},
            }
    except Exception:
        pass
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="M04_PaperTrading Unified CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_trig = sub.add_parser("check-triggers", help="Check M03 changes, regime anomalies, and trial cadence.")
    p_trig.add_argument("--ticker", default="KRX:005930")
    p_trig.add_argument("--source", choices=["auto", "live", "cache", "fallback"], default="auto")

    p_val = sub.add_parser("validate", help="Validate all M03 strategies across scenarios.")
    p_val.add_argument("--ticker", default="KRX:005930")
    p_val.add_argument("--source", choices=["auto", "live", "cache", "fallback"], default="auto")
    p_val.add_argument("--use-discovery", action="store_true", help="Use top ticker from M02 daily discovery if available")
    p_val.add_argument("--save-report", action="store_true")
    p_val.add_argument("--output", choices=["markdown", "json"], default="markdown")

    p_trial = sub.add_parser("trial", help="Run periodic market anomaly scan & register new scenarios.")
    p_trial.add_argument("--tickers", default="KRX:005930,NASDAQ:NVDA,SP:SPX")
    p_trial.add_argument("--use-discovery", action="store_true", help="Merge top tickers from M02 daily discovery")
    p_trial.add_argument("--use-outlook", action="store_true", help="Include M02 global market-open outlook summary")
    p_trial.add_argument("--source", choices=["auto", "live", "cache", "fallback"], default="auto")

    p_imp = sub.add_parser("improve", help="Run Walk-Forward IS/OOS optimization for a strategy.")
    p_imp.add_argument("--strategy", required=True, help="Strategy ID substring or full ID.")
    p_imp.add_argument("--ticker", default="KRX:005930")
    p_imp.add_argument("--source", choices=["auto", "live", "cache", "fallback"], default="auto")

    p_rec = sub.add_parser("recursive", help="Run recursive evaluation, lessons-learned criteria refinement, and breakpoint loop.")
    p_rec.add_argument("--ticker", default="KRX:005930")
    p_rec.add_argument("--source", choices=["auto", "live", "cache", "fallback"], default="auto")
    p_rec.add_argument("--max-iter", type=int, default=5)
    p_rec.add_argument("--patience", type=int, default=2)
    p_rec.add_argument("--max-seconds", type=float, default=30.0)
    p_rec.add_argument("--output", choices=["markdown", "json"], default="markdown")

    args = parser.parse_args()

    if args.command == "check-triggers":
        m03_changed, cur_hash, prev_hash = detect_m03_changes(update_cache=False)
        snap, spec, _ = identify_and_register_new_scenario(ticker=args.ticker, source=args.source)
        sched = calculate_trial_cadence(
            m03_changed=m03_changed,
            regime_anomaly_detected=bool(snap.anomalies),
        )
        print(
            json.dumps(
                {
                    "m03_changed": m03_changed,
                    "m03_hash": cur_hash[:12],
                    "prev_hash": prev_hash[:12] if prev_hash else None,
                    "regime_snapshot": asdict(snap),
                    "new_scenario_id": spec.scenario_id if spec else None,
                    "trial_schedule": asdict(sched),
                },
                ensure_ascii=False,
                indent=2,
            )
        )

    elif args.command == "validate":
        target_ticker = _resolve_discovery_tickers([args.ticker], getattr(args, "use_discovery", False))[0]
        scenarios = build_all_scenarios(ticker=target_ticker, source=args.source)
        report = evaluate_all_strategies(scenarios)
        detect_m03_changes(update_cache=True)
        record_trial_run()
        if args.save_report:
            md_p, json_p = save_evaluation_reports(report)
            report["saved_files"] = {"markdown": str(md_p), "json": str(json_p)}
        if args.output == "json":
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(render_evaluation_markdown(report))

    elif args.command == "trial":
        base_tickers = [x.strip() for x in args.tickers.split(",") if x.strip()]
        target_tickers = _resolve_discovery_tickers(base_tickers, getattr(args, "use_discovery", False))
        results = []
        for t in target_tickers:
            snap, spec, saved = identify_and_register_new_scenario(ticker=t, source=args.source)
            results.append(
                {
                    "ticker": t,
                    "regime": snap.regime,
                    "anomalies": snap.anomalies,
                    "new_scenario_id": spec.scenario_id if spec else None,
                    "newly_registered": saved,
                }
            )
        record_trial_run()
        payload = {"trial_results": results}
        outlook_summary = _load_market_open_outlook(getattr(args, "use_outlook", False))
        if outlook_summary:
            payload["market_open_outlook"] = outlook_summary
        print(json.dumps(payload, ensure_ascii=False, indent=2))

    elif args.command == "improve":
        strategies = load_m03_strategies()
        matched = [s for s in strategies if args.strategy in s.strategy_id]
        if not matched:
            print(json.dumps({"error": f"No strategy matching '{args.strategy}'"}))
            sys.exit(1)
        scenarios = build_all_scenarios(ticker=args.ticker, source=args.source)
        target_sc = next((s for s in scenarios if s.scenario_id == "REP_M01_ACTUAL_WINDOW"), scenarios[0])
        out = [improve_strategy_walk_forward(s, target_sc) for s in matched]
        print(json.dumps(out, ensure_ascii=False, indent=2))

    elif args.command == "recursive":
        bp = LoopBreakpoints(
            max_iterations=args.max_iter,
            convergence_patience=args.patience,
            max_seconds=args.max_seconds,
        )
        res = run_recursive_lifecycle(
            ticker=args.ticker,
            source=args.source,
            breakpoints=bp,
            save_outputs=True,
        )
        if args.output == "json":
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(render_recursive_markdown(res))


if __name__ == "__main__":
    main()
