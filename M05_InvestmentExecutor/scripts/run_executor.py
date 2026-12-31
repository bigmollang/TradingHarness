"""Unified CLI entrypoint for M05_InvestmentExecutor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m05_core import (
    allocate_capital,
    check_brokerage_env,
    confirm_deposit,
    estimate_required_capital,
    evaluate_month,
    execute_trades,
    sync_exit_orders,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="M05_InvestmentExecutor CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check-env", help="Inspect M01 .env for brokerage execution API readiness")

    p_req = sub.add_parser("request-deposit", help="Estimate required capital and generate deposit request")
    p_req.add_argument("--regime", help="Override detected market regime (BULL, BEAR, SIDEWAYS, STAGFLATION, HIGH_VOL, CRISIS)")

    p_conf = sub.add_parser("confirm-deposit", help="Record user deposit confirmation and actual deposited amount")
    p_conf.add_argument("--confirmed", action="store_true", help="Confirm deposit was completed")
    p_conf.add_argument("--amount", type=float, required=True, help="Actual deposited amount in KRW")
    p_conf.add_argument("--note", default="", help="Optional deposit note")

    p_alloc = sub.add_parser("allocate", help="Allocate confirmed capital across strategies using M04 + regime + M05 priority")
    p_alloc.add_argument("--regime", help="Override detected market regime")

    p_exec = sub.add_parser("execute", help="Execute strategy trades (defaults to dry-run/paper)")
    p_exec.add_argument("--live", action="store_true", help="Submit live orders (requires KIS_TRADING_MODE=live and KIS_ACCOUNT_NO)")
    p_exec.add_argument("--submit-api", action="store_true", help="Actually call KIS order API (otherwise dry-run ledger)")
    p_exec.add_argument("--max-strategies", type=int, default=5)
    p_exec.add_argument("--strategy", help="Optional single strategy_id to execute/retry")
    p_exec.add_argument("--use-discovery", action="store_true", help="Select KIS-tradable picks from M02 daily_discovery.json")

    p_exit = sub.add_parser("sync-exits", help="Sync M02+M03+M04 stop-loss/take-profit/pyramiding rules and place sell reservations")
    p_exit.add_argument("--live", action="store_true", help="Submit live reservation sell orders to KIS")
    p_exit.add_argument("--submit-api", action="store_true", help="Actually call KIS reservation API")
    p_exit.add_argument("--refresh", action="store_true", help="Re-submit reservation orders when dynamic levels change")

    p_eval = sub.add_parser("evaluate-month", help="Run monthly after-tax evaluation, lessons learned, and M03 directives")
    p_eval.add_argument("--month", help="Target month YYYY-MM (defaults to current month)")
    p_eval.add_argument("--input", help="Optional monthly performance JSON path")

    args = parser.parse_args()

    if args.command == "check-env":
        result = check_brokerage_env()
    elif args.command == "request-deposit":
        result = estimate_required_capital(regime_override=args.regime)
    elif args.command == "confirm-deposit":
        result = confirm_deposit(confirmed=args.confirmed, actual_amount_krw=args.amount, note=args.note)
    elif args.command == "allocate":
        result = allocate_capital(regime_override=args.regime)
    elif args.command == "execute":
        result = execute_trades(
            live=args.live,
            dry_run=not args.submit_api,
            max_strategies=args.max_strategies,
            strategy_filter=args.strategy,
            use_discovery=args.use_discovery,
        )
    elif args.command == "sync-exits":
        result = sync_exit_orders(live=args.live, dry_run=not args.submit_api, refresh=args.refresh)
    elif args.command == "evaluate-month":
        result = evaluate_month(month=args.month, input_path=Path(args.input) if args.input else None)
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
