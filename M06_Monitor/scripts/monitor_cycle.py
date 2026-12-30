"""Active monitoring cycle runner & cross-module wake-up dispatcher for M06_Monitor.

Runs on the dynamic monitoring schedule, evaluates current market regime and
feedback-loop triggers, and wakes up sibling modules (M01_Scraper, M02_Analyzer,
M03_Strategy, M04_PaperTrading, M05_InvestmentExecutor) based on monitoring results.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from common import MODULE_ROOT, WORKSPACE_PARENT, load_config, load_json, save_json
import dynamic_scheduler

DEFAULT_M05_BLOCK_PATH = WORKSPACE_PARENT / "M05_InvestmentExecutor" / "state" / "m06_block_signal.json"


class CycleLockError(RuntimeError):
    """Raised when an active cycle lock prevents concurrent execution."""


class CycleFileLock:
    """Exclusive file lock using atomic O_CREAT|O_EXCL creation."""

    def __init__(self, lock_path: Path, stale_seconds: float = 600.0) -> None:
        self.lock_path = lock_path
        self.stale_seconds = stale_seconds
        self._acquired = False

    def acquire(self) -> bool:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        if self.lock_path.exists():
            age = time.time() - self.lock_path.stat().st_mtime
            if age > self.stale_seconds:
                try:
                    self.lock_path.unlink()
                except OSError:
                    return False
            else:
                return False
        try:
            fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps({"pid": os.getpid(), "acquired_at": datetime.now().isoformat()}))
            self._acquired = True
            return True
        except FileExistsError:
            return False

    def release(self) -> None:
        if self._acquired and self.lock_path.exists():
            try:
                self.lock_path.unlink()
            finally:
                self._acquired = False

    def __enter__(self) -> "CycleFileLock":
        if not self.acquire():
            raise CycleLockError(f"Lock already held: {self.lock_path}")
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.release()


def _resolve_cwd(cwd_spec: str) -> Path:
    p = Path(cwd_spec)
    if p.is_absolute():
        return p
    return (MODULE_ROOT / p).resolve()


def _detect_triggers(
    regime: str,
    reserve_order_pending: bool,
    market_close: bool,
    missed_surge_detected: bool,
    schedules: dict[str, dict[str, Any]],
    proposals_path: Path,
) -> tuple[list[str], list[str]]:
    """Determine active monitoring triggers and any validated upgrade proposal IDs."""
    triggers: list[str] = []
    if regime == "event_surge":
        triggers.append("event_surge")
    elif regime == "volatility_alert" or reserve_order_pending:
        triggers.append("volatility_alert")
    elif market_close:
        triggers.append("normal_market_close")

    if missed_surge_detected:
        triggers.append("missed_surge_detected")

    validated_ids: list[str] = []
    any_regular_open = any(
        s.get("market_status", {}).get("is_regular_open", False) for s in schedules.values()
    )
    proposals_data = load_json(proposals_path) or {}
    for prop in proposals_data.get("proposals", []):
        if prop.get("status") == "validated":
            validated_ids.append(prop["proposal_id"])

    if validated_ids and not any_regular_open:
        triggers.append("upgrade_validated_after_hours")

    return triggers, validated_ids


def _build_wake_up_plan(
    triggers: list[str],
    rules: dict[str, list[dict[str, Any]]],
    validated_proposal_ids: list[str],
    allow_live: bool,
) -> list[dict[str, Any]]:
    """Expand triggers into concrete module wake-up tasks, deduplicating identical commands."""
    plan: list[dict[str, Any]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()

    for trig in triggers:
        for rule in rules.get(trig, []):
            cmd = list(rule["command"])
            if cmd and cmd[0] == "python":
                cmd[0] = sys.executable

            if not allow_live and any(flag in cmd for flag in ("--live", "--submit-api")):
                continue

            if trig == "upgrade_validated_after_hours" and rule.get("target_module") == "M06_Monitor":
                for pid in validated_proposal_ids:
                    p_cmd = cmd + ["--id", pid]
                    key = (rule["target_module"], tuple(p_cmd))
                    if key not in seen:
                        seen.add(key)
                        plan.append({
                            "trigger": trig,
                            "target_module": rule["target_module"],
                            "cwd": str(_resolve_cwd(rule.get("cwd", "."))),
                            "command": p_cmd,
                            "reason": f"{rule.get('reason', '')} ({pid})".strip(),
                        })
                continue

            key = (rule["target_module"], tuple(cmd))
            if key not in seen:
                seen.add(key)
                plan.append({
                    "trigger": trig,
                    "target_module": rule["target_module"],
                    "cwd": str(_resolve_cwd(rule.get("cwd", "."))),
                    "command": cmd,
                    "reason": rule.get("reason", ""),
                })

    return plan


def _dispatch_task(
    task: dict[str, Any],
    timeout_seconds: int,
    dry_run: bool,
    max_retries: int = 0,
    backoff_seconds: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Execute or dry-run a single module wake-up task with timeout and retry backoff."""
    cwd = Path(task["cwd"])
    cmd = task["command"]

    if dry_run:
        return {**task, "status": "planned_dry_run", "returncode": None, "attempts": 0}

    if not cwd.is_dir():
        return {**task, "status": "missing_target", "returncode": None, "attempts": 0, "error": f"Directory not found: {cwd}"}

    last_result: dict[str, Any] = {}
    total_attempts = max(1, max_retries + 1)
    for attempt in range(1, total_attempts + 1):
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                encoding="utf-8",
                errors="replace",
            )
            last_result = {
                **task,
                "status": "ok" if proc.returncode == 0 else "failed",
                "returncode": proc.returncode,
                "attempts": attempt,
                "stdout_tail": proc.stdout[-500:] if proc.stdout else "",
                "stderr_tail": proc.stderr[-500:] if proc.stderr else "",
            }
            if proc.returncode == 0:
                return last_result
        except subprocess.TimeoutExpired:
            last_result = {
                **task,
                "status": "timeout",
                "returncode": None,
                "attempts": attempt,
                "error": f"Timed out after {timeout_seconds}s",
            }
        except Exception as exc:
            last_result = {
                **task,
                "status": "error",
                "returncode": None,
                "attempts": attempt,
                "error": str(exc),
            }
        if attempt < total_attempts and backoff_seconds > 0:
            sleep_fn(backoff_seconds * (2 ** (attempt - 1)))

    return last_result


def _propagate_m05_block_if_failed(
    dispatch_results: list[dict[str, Any]],
    cycle_id: str,
    block_path: Path | None = None,
) -> dict[str, Any] | None:
    """Propagate M05 execution block signal when any wake-up dispatch fails or times out."""
    failures = [d for d in dispatch_results if d.get("status") in ("failed", "timeout", "error", "missing_target")]
    if not failures:
        return None
    target = block_path or DEFAULT_M05_BLOCK_PATH
    payload = {
        "blocked": True,
        "cycle_id": cycle_id,
        "reason": f"M06 dispatch failure: {[f.get('target_module') + ':' + str(f.get('status')) for f in failures]}",
        "failed_dispatches": [
            {"target_module": f.get("target_module"), "status": f.get("status"), "error": f.get("error", "")}
            for f in failures
        ],
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    save_json(target, payload)
    return payload


def run_cycle(
    regime: str = "normal",
    strategy_id: str | None = None,
    strategy_interval: str | None = None,
    reserve_order_pending: bool = False,
    market_close: bool = False,
    missed_surge_detected: bool = False,
    markets: list[str] | None = None,
    dry_run: bool = False,
    force: bool = False,
    now: datetime | None = None,
    config_path: Path | None = None,
    state_path: Path | None = None,
    cycles_dir: Path | None = None,
    proposals_path: Path | None = None,
    lock_path: Path | None = None,
    m05_block_path: Path | None = None,
) -> dict[str, Any]:
    """Run one M06_Monitor cycle and dispatch wake-ups to other modules as needed."""
    cfg = load_config(config_path)
    runner_cfg = cfg.get("cycle_runner", {})

    if not runner_cfg.get("enabled", False) and not force:
        return {"status": "disabled", "message": "cycle_runner.enabled is false in monitor_config.json"}

    st_path = state_path or (MODULE_ROOT / runner_cfg.get("state_file", "memory/cycle_state.json"))
    l_path = lock_path or st_path.with_suffix(".lock")
    stale_s = float(runner_cfg.get("lock_stale_seconds", 600))
    lock = CycleFileLock(l_path, stale_seconds=stale_s)
    if not lock.acquire():
        return {"status": "locked_skip", "message": f"Concurrent cycle lock active: {l_path}"}

    try:
        c_dir = cycles_dir or (MODULE_ROOT / runner_cfg.get("cycles_dir", "evaluations/cycles"))
        p_path = proposals_path or (MODULE_ROOT / "upgrades" / "proposals.json")
        target_markets = markets or runner_cfg.get("default_markets", ["KRX", "US"])

        schedules: dict[str, dict[str, Any]] = {}
        for m in target_markets:
            schedules[m] = dynamic_scheduler.compute_next_monitor(
                market=m,
                regime=regime,
                strategy_id=strategy_id,
                strategy_interval=strategy_interval,
                reserve_order_pending=reserve_order_pending,
                now=now,
                config_path=config_path,
            )

        earliest_next = min(s["next_check_kst"] for s in schedules.values())
        now_iso = next(iter(schedules.values()))["kst_now"]

        prev_state = load_json(st_path) or {}
        prev_next = prev_state.get("next_check_kst")
        escalated = regime in {"volatility_alert", "event_surge"} or reserve_order_pending or missed_surge_detected

        if not force and not escalated and prev_next and now_iso < prev_next:
            return {
                "status": "skipped_until_next_check",
                "kst_now": now_iso,
                "next_check_kst": prev_next,
                "regime": regime,
            }

        triggers, validated_ids = _detect_triggers(
            regime=regime,
            reserve_order_pending=reserve_order_pending,
            market_close=market_close,
            missed_surge_detected=missed_surge_detected,
            schedules=schedules,
            proposals_path=p_path,
        )

        plan = _build_wake_up_plan(
            triggers=triggers,
            rules=runner_cfg.get("wake_up_rules", {}),
            validated_proposal_ids=validated_ids,
            allow_live=bool(runner_cfg.get("allow_live_execution", False)),
        )

        timeout_s = int(runner_cfg.get("dispatch_timeout_seconds", 120))
        max_retries = int(runner_cfg.get("dispatch_max_retries", 1))
        backoff_s = float(runner_cfg.get("dispatch_backoff_seconds", 1.0))
        dispatch_results = [
            _dispatch_task(task, timeout_s, dry_run=dry_run, max_retries=max_retries, backoff_seconds=backoff_s)
            for task in plan
        ]

        cycle_id = f"cycle_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        m05_block = _propagate_m05_block_if_failed(dispatch_results, cycle_id=cycle_id, block_path=m05_block_path)
        report = {
            "cycle_id": cycle_id,
            "status": "completed",
            "dry_run": dry_run,
            "kst_now": now_iso,
            "regime": regime,
            "triggers": triggers,
            "next_check_kst": earliest_next,
            "schedules": {
                m: {
                    "effective_regime": s["effective_regime"],
                    "interval_label": s["interval_label"],
                    "next_check_kst": s["next_check_kst"],
                    "session": s["market_status"]["session"],
                }
                for m, s in schedules.items()
            },
            "wake_up_dispatches": dispatch_results,
            "m05_block_propagated": m05_block is not None,
        }

        state = {
            "enabled": bool(runner_cfg.get("enabled", False)),
            "cron_expression": runner_cfg.get("cron_expression", "*/15 * * * *"),
            "last_cycle_id": cycle_id,
            "last_run_kst": now_iso,
            "last_regime": regime,
            "last_triggers": triggers,
            "next_check_kst": earliest_next,
            "last_dispatched_modules": [d["target_module"] for d in dispatch_results],
            "m05_block_propagated": m05_block is not None,
        }
        save_json(st_path, state)
        save_json(c_dir / f"{cycle_id}.json", report)
        return report
    finally:
        lock.release()


def main() -> None:
    parser = argparse.ArgumentParser(description="M06_Monitor active cycle runner & wake-up dispatcher.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Execute one monitoring cycle and wake up target modules")
    p_run.add_argument("--regime", default="normal", choices=["normal", "volatility_alert", "event_surge"])
    p_run.add_argument("--strategy-id", default=None)
    p_run.add_argument("--strategy-interval", default=None)
    p_run.add_argument("--reserve-pending", action="store_true")
    p_run.add_argument("--market-close", action="store_true")
    p_run.add_argument("--missed-surge", action="store_true")
    p_run.add_argument("--markets", nargs="+", default=None)
    p_run.add_argument("--dry-run", action="store_true", help="Plan wake-ups without executing subprocesses")
    p_run.add_argument("--force", action="store_true", help="Run even if cycle_runner is disabled or before next_check_kst")

    sub.add_parser("status", help="Show current cycle_runner configuration and cycle_state.json")

    args = parser.parse_args()
    if args.command == "status":
        cfg = load_config()
        runner_cfg = cfg.get("cycle_runner", {})
        st_path = MODULE_ROOT / runner_cfg.get("state_file", "memory/cycle_state.json")
        out = {
            "enabled": runner_cfg.get("enabled", False),
            "cron_expression": runner_cfg.get("cron_expression"),
            "default_markets": runner_cfg.get("default_markets"),
            "state": load_json(st_path, default={}),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    res = run_cycle(
        regime=args.regime,
        strategy_id=args.strategy_id,
        strategy_interval=args.strategy_interval,
        reserve_order_pending=args.reserve_pending,
        market_close=args.market_close,
        missed_surge_detected=args.missed_surge,
        markets=args.markets,
        dry_run=args.dry_run,
        force=args.force,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
