"""Unified CLI entrypoint for TradingHarness (M01~M06)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lessons_aggregator import aggregate_lessons
from run_all_tests import run_all


def get_harness_status() -> dict[str, Any]:
    """Inspect module presence, kill-switch status, and cross-module contracts."""
    m03_scripts = HARNESS_ROOT / "M03_Strategy" / "scripts"
    m05_scripts = HARNESS_ROOT / "M05_InvestmentExecutor" / "scripts"
    for p in (m03_scripts, m05_scripts):
        if p.exists() and str(p) not in sys.path:
            sys.path.insert(0, str(p))

    from check_m01_m02_contract import audit_cross_module_contracts
    from m05_core.config import check_brokerage_env, get_kill_switch_state

    modules = [f"M0{i}_{name}" for i, name in [
        (1, "Scraper"), (2, "Analyzer"), (3, "Strategy"),
        (4, "PaperTrading"), (5, "InvestmentExecutor"), (6, "Monitor"),
    ]]
    return {
        "harness_root": str(HARNESS_ROOT),
        "modules_present": {m: (HARNESS_ROOT / m).is_dir() for m in modules},
        "kill_switch_and_safety": get_kill_switch_state(),
        "brokerage_readiness": check_brokerage_env(),
        "cross_module_contract": audit_cross_module_contracts(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="TradingHarness Unified CLI (M01~M06)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Inspect module health, kill-switch, and M01~M06 contract status")
    sub.add_parser("test-all", help="Run all contract audits and M03~M06 test suites")
    sub.add_parser("lessons", help="Aggregate multi-module lessons learned across M04/M05/M06")

    p_cycle = sub.add_parser("cycle", help="Run M06_Monitor cycle (dry-run by default)")
    p_cycle.add_argument("--regime", default="normal", choices=["normal", "volatility_alert", "event_surge"])
    p_cycle.add_argument("--execute", action="store_true", help="Actually dispatch wake-ups instead of dry-run")
    p_cycle.add_argument("--force", action="store_true", help="Force cycle even before next_check_kst")

    args = parser.parse_args()

    if args.command == "status":
        print(json.dumps(get_harness_status(), ensure_ascii=False, indent=2))
    elif args.command == "test-all":
        sys.exit(run_all())
    elif args.command == "lessons":
        print(json.dumps(aggregate_lessons(HARNESS_ROOT), ensure_ascii=False, indent=2))
    elif args.command == "cycle":
        cmd = [
            sys.executable,
            "-B",
            str(HARNESS_ROOT / "M06_Monitor" / "scripts" / "monitor_cycle.py"),
            "run",
            "--regime",
            args.regime,
        ]
        if not args.execute:
            cmd.append("--dry-run")
        if args.force:
            cmd.append("--force")
        proc = subprocess.run(cmd, cwd=str(HARNESS_ROOT / "M06_Monitor"))
        sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
