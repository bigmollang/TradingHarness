"""Benchmark script to compare M04_PaperTrading functionality & performance before/after refactoring."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m04_core import build_all_scenarios, evaluate_all_strategies, load_m03_strategies


def run_benchmark() -> dict:
    t0 = time.perf_counter()
    scenarios = build_all_scenarios(ticker="KRX:005930", source="fallback", include_discovered=False)
    t1 = time.perf_counter()
    strategies = load_m03_strategies()
    report = evaluate_all_strategies(scenarios, strategies=strategies)
    t2 = time.perf_counter()

    eval_fingerprint = {
        ev["strategy_id"]: {
            "verdict": ev["verdict"],
            "rep_avg_sharpe": ev["rep_avg_sharpe"],
            "rep_avg_return_pct": ev["rep_avg_return_pct"],
            "exc_worst_mdd_pct": ev["exc_worst_mdd_pct"],
        }
        for ev in report["evaluations"]
    }

    return {
        "scenario_build_ms": round((t1 - t0) * 1000.0, 2),
        "full_eval_ms": round((t2 - t1) * 1000.0, 2),
        "total_ms": round((t2 - t0) * 1000.0, 2),
        "strategy_count": report["strategy_count"],
        "scenario_count": report["scenario_count"],
        "verdict_summary": report["verdict_summary"],
        "eval_fingerprint": eval_fingerprint,
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), ensure_ascii=False, indent=2))
