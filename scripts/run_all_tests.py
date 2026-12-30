"""Unified test & contract gate runner for TradingHarness (M01~M06)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parent.parent

TEST_SUITES: list[tuple[str, list[str]]] = [
    ("M01-M06 Contract Audit", [sys.executable, "-B", str(HARNESS_ROOT / "M03_Strategy" / "scripts" / "check_m01_m02_contract.py")]),
    ("M03_Strategy", [sys.executable, "-B", "-m", "unittest", str(HARNESS_ROOT / "M03_Strategy" / "tests" / "test_strategies.py")]),
    ("M04_PaperTrading", [sys.executable, "-B", "-m", "unittest", str(HARNESS_ROOT / "M04_PaperTrading" / "tests" / "test_paper_trading.py")]),
    ("M05_InvestmentExecutor", [sys.executable, "-B", "-m", "unittest", str(HARNESS_ROOT / "M05_InvestmentExecutor" / "tests" / "test_executor.py")]),
    ("M06_Monitor", [sys.executable, "-B", "-m", "unittest", str(HARNESS_ROOT / "M06_Monitor" / "tests" / "test_m06_monitor.py")]),
]


def run_all() -> int:
    """Run all contract audits and unit/integration test suites. Returns 0 iff all pass."""
    failed: list[str] = []
    for name, cmd in TEST_SUITES:
        print(f"=== [{name}] ===")
        proc = subprocess.run(cmd, cwd=str(HARNESS_ROOT))
        if proc.returncode != 0:
            failed.append(name)
    if failed:
        print(f"\nFAILED SUITES: {failed}")
        return 1
    print("\nALL TRADING HARNESS SUITES PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(run_all())
