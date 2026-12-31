"""Background scheduled runner for TradingHarness (M06_Monitor + M05_InvestmentExecutor).

Designed to be invoked every 15 minutes by Windows Task Scheduler.
Runs M06_Monitor dynamic cycle and, when --live-trade is enabled during regular
market hours (KRX/US) with safety guards clear, dispatches M05 live execution
and exit-order synchronization.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent
M01_SCRAPERS = HARNESS_ROOT / "M01_Scraper" / "scrapers"
M05_SCRIPTS = HARNESS_ROOT / "M05_InvestmentExecutor" / "scripts"
M06_SCRIPTS = HARNESS_ROOT / "M06_Monitor" / "scripts"
LOG_DIR = HARNESS_ROOT / "logs"

for path_entry in (M01_SCRAPERS, M05_SCRIPTS, M06_SCRIPTS):
    if str(path_entry) not in sys.path:
        sys.path.insert(0, str(path_entry))


def _setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"scheduled_cycle_{datetime.now().strftime('%Y%m%d')}.log"
    logger = logging.getLogger("scheduled_cycle")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


def _run_subprocess(cmd: list[str], cwd: Path, timeout_seconds: int = 180) -> dict[str, Any]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "command": cmd,
        "cwd": str(cwd),
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-800:] if proc.stdout else "",
        "stderr_tail": proc.stderr[-800:] if proc.stderr else "",
    }


def _check_regular_markets_open() -> dict[str, bool]:
    import market_hours  # type: ignore[import-not-found]

    statuses: dict[str, bool] = {}
    for market in ("KRX", "US"):
        info = market_hours.get_market_status(market)
        statuses[market] = bool(info.get("is_regular_open", False))
    return statuses


def _run_daily_discovery_supply(logger: logging.Logger, dry_run: bool = False) -> dict[str, Any]:
    """Run M02 daily discovery once per day and supply candidates to M03 and M04."""
    m02_dir = HARNESS_ROOT / "M02_Analyzer"
    if str(m02_dir) not in sys.path:
        sys.path.insert(0, str(m02_dir))
    from daily_discovery import load_latest_discovery  # type: ignore[import-not-found]
    from market_open_outlook import load_latest_outlook  # type: ignore[import-not-found]

    today_cached = load_latest_discovery(max_age_days=0)
    today_outlook = load_latest_outlook(max_age_days=0)
    if today_cached and today_outlook:
        return {
            "status": "already_discovered_today",
            "generated_date": today_cached.get("generated_date"),
            "counts": today_cached.get("counts", {}),
            "global_recommended_regime": today_outlook.get("global_recommended_regime"),
        }

    if dry_run:
        return {
            "status": "planned_dry_run",
            "steps": [
                "M02 daily_discovery.py",
                "M02 market_open_outlook.py",
                "M03 run_strategy.py --source m01-m02 --market all",
                "M04 run_paper_trading.py trial --use-discovery --use-outlook",
            ],
        }

    steps: list[dict[str, Any]] = []
    if not today_cached:
        m02_res = _run_subprocess([sys.executable, "-B", "daily_discovery.py"], cwd=m02_dir, timeout_seconds=180)
        steps.append({"step": "M02_discovery", "returncode": m02_res["returncode"]})
        logger.info("M02 daily_discovery rc=%s", m02_res["returncode"])
    else:
        m02_res = {"returncode": 0}

    if not today_outlook:
        outlook_res = _run_subprocess([sys.executable, "-B", "market_open_outlook.py"], cwd=m02_dir, timeout_seconds=180)
        steps.append({"step": "M02_market_open_outlook", "returncode": outlook_res["returncode"]})
        logger.info("M02 market_open_outlook rc=%s", outlook_res["returncode"])

        eval_res = _run_subprocess([sys.executable, "-B", "outlook_evaluator.py"], cwd=m02_dir, timeout_seconds=180)
        steps.append({"step": "M02_outlook_evaluator", "returncode": eval_res["returncode"]})
        logger.info("M02 outlook_evaluator rc=%s", eval_res["returncode"])

    if m02_res["returncode"] == 0:
        m03_dir = HARNESS_ROOT / "M03_Strategy"
        m03_res = _run_subprocess(
            [sys.executable, "-B", "scripts/run_strategy.py", "--source", "m01-m02", "--market", "all", "--output", "json"],
            cwd=m03_dir,
            timeout_seconds=180,
        )
        steps.append({"step": "M03_all", "returncode": m03_res["returncode"]})
        logger.info("M03 strategy (all) rc=%s", m03_res["returncode"])

        m04_dir = HARNESS_ROOT / "M04_PaperTrading"
        m04_res = _run_subprocess(
            [sys.executable, "-B", "scripts/run_paper_trading.py", "trial", "--use-discovery", "--use-outlook"],
            cwd=m04_dir,
            timeout_seconds=180,
        )
        steps.append({"step": "M04_trial", "returncode": m04_res["returncode"]})
        logger.info("M04 trial --use-discovery --use-outlook rc=%s", m04_res["returncode"])
    else:
        logger.warning("M02 daily_discovery failed: %s", m02_res["stderr_tail"] or m02_res["stdout_tail"])

    return {"status": "completed", "steps": steps}


def run_scheduled_cycle(
    regime: str = "normal",
    live_trade: bool = False,
    dry_run: bool = False,
    force_monitor: bool = False,
) -> dict[str, Any]:
    """Execute one scheduled M06 monitoring cycle and optional M05 trading pass."""
    logger = _setup_logger()
    from m05_core.config import get_kill_switch_state
    import monitor_cycle  # type: ignore[import-not-found]

    safety = get_kill_switch_state()
    market_open = _check_regular_markets_open()
    any_open = any(market_open.values())

    logger.info(
        "Cycle start | regime=%s live_trade=%s dry_run=%s markets_open=%s kill_switch=%s m06_blocked=%s",
        regime,
        live_trade,
        dry_run,
        market_open,
        safety["kill_switch_active"],
        safety["m06_blocked"],
    )

    m06_result = monitor_cycle.run_cycle(
        regime=regime,
        dry_run=dry_run,
        force=force_monitor,
    )
    logger.info("M06_Monitor result: %s", json.dumps(m06_result, ensure_ascii=False))

    discovery_result = _run_daily_discovery_supply(logger, dry_run=dry_run)
    logger.info("Daily discovery supply: %s", json.dumps(discovery_result, ensure_ascii=False))

    m05_results: list[dict[str, Any]] = []
    if safety["kill_switch_active"] or safety["m06_blocked"]:
        logger.warning("M05 execution skipped due to safety block: %s", safety.get("reason", ""))
    elif not live_trade and not dry_run:
        logger.info("M05 live execution not requested (--live-trade omitted).")
    elif any_open or dry_run:
        m05_cwd = HARNESS_ROOT / "M05_InvestmentExecutor"
        exec_cmd = [sys.executable, "-B", "scripts/run_executor.py", "execute", "--use-discovery"]
        exit_cmd = [sys.executable, "-B", "scripts/run_executor.py", "sync-exits"]
        if live_trade and not dry_run:
            exec_cmd.extend(["--live", "--submit-api"])
            exit_cmd.extend(["--live", "--submit-api"])

        for label, cmd in (("execute", exec_cmd), ("sync-exits", exit_cmd)):
            res = _run_subprocess(cmd, cwd=m05_cwd)
            m05_results.append({"step": label, **res})
            logger.info(
                "M05 %s rc=%s",
                label,
                res["returncode"],
            )
            if res["returncode"] != 0:
                logger.error("M05 %s failed: %s", label, res["stderr_tail"] or res["stdout_tail"])
    else:
        logger.info("All target regular markets (KRX/US) are closed; skipping M05 execute/sync-exits.")

    summary = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "markets_open": market_open,
        "safety": safety,
        "m06_monitor": m06_result,
        "daily_discovery_supply": discovery_result,
        "m05_executor": m05_results,
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="TradingHarness scheduled background cycle runner")
    parser.add_argument("--regime", default="normal", choices=["normal", "volatility_alert", "event_surge"])
    parser.add_argument("--live-trade", action="store_true", help="Enable M05 live order execution during market hours")
    parser.add_argument("--dry-run", action="store_true", help="Run full cycle in safe dry-run mode (no live orders)")
    parser.add_argument("--force-monitor", action="store_true", help="Force M06 cycle even before next_check_kst")
    args = parser.parse_args()

    result = run_scheduled_cycle(
        regime=args.regime,
        live_trade=args.live_trade,
        dry_run=args.dry_run,
        force_monitor=args.force_monitor,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
