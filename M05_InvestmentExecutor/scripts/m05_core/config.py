"""Configuration, workspace paths, and M01 .env brokerage API inspection."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

M05_ROOT = Path(__file__).resolve().parent.parent.parent
WORKSPACE_PARENT = M05_ROOT.parent
M01_ROOT = WORKSPACE_PARENT / "M01_Scraper"
M02_ROOT = WORKSPACE_PARENT / "M02_Analyzer"
M03_ROOT = WORKSPACE_PARENT / "M03_Strategy"
M04_ROOT = WORKSPACE_PARENT / "M04_PaperTrading"

STATE_DIR = M05_ROOT / "state"
REPORTS_DIR = M05_ROOT / "reports"
DOCS_DIR = M05_ROOT / "docs"

DEFAULT_EARNED_INCOME_KRW = 100_000_000  # 사용자 근로소득 1억 원 기준
DEFAULT_CASH_BUFFER_RATIO = 0.15
DEFAULT_COST_RESERVE_RATIO = 0.02
MAX_SINGLE_STRATEGY_WEIGHT = 0.35

BASE_STRATEGY_UNITS_KRW: dict[str, int] = {
    "SM01": 3_000_000,
    "SM02": 2_000_000,
    "SM03": 2_000_000,
    "SM04": 2_500_000,
    "SM05": 2_000_000,
    "SM06": 2_000_000,
}


def ensure_dirs() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


VALID_DATA_ORIGINS: frozenset[str] = frozenset({"LIVE", "CACHE", "SYNTHETIC", "FALLBACK"})
EXECUTION_BLOCKED_ORIGINS: frozenset[str] = frozenset({"SYNTHETIC", "FALLBACK"})


class DataOriginGuardError(ValueError):
    """Raised when SYNTHETIC/FALLBACK or invalid data_origin reaches M05 execution."""


class KillSwitchActiveError(RuntimeError):
    """Raised when live execution is blocked by kill switch or M06 block signal."""


class ReconciliationError(RuntimeError):
    """Raised when holdings, pending orders, or exit reservations fail reconciliation."""


def get_kill_switch_state() -> dict[str, Any]:
    """Return current kill-switch and M06 block signal status (live disabled by default)."""
    ks_path = STATE_DIR / "kill_switch.json"
    m06_block_path = STATE_DIR / "m06_block_signal.json"
    ks_data: dict[str, Any] = {}
    if ks_path.exists():
        import json

        ks_data = json.loads(ks_path.read_text(encoding="utf-8"))
    m06_data: dict[str, Any] = {}
    if m06_block_path.exists():
        import json

        m06_data = json.loads(m06_block_path.read_text(encoding="utf-8"))

    env_ks = os.environ.get("M05_KILL_SWITCH", "").strip().lower() in ("1", "true", "yes", "on")
    active = bool(ks_data.get("active", False)) or env_ks
    m06_blocked = bool(m06_data.get("blocked", False))
    return {
        "live_enabled_by_default": False,
        "kill_switch_active": active,
        "m06_blocked": m06_blocked,
        "reason": ks_data.get("reason") or m06_data.get("reason") or ("env:M05_KILL_SWITCH" if env_ks else ""),
    }


def assert_live_execution_allowed(live: bool, dry_run: bool) -> None:
    """Enforce that live execution is disabled by default and blocked when kill-switch/M06 block is active."""
    if not live or dry_run:
        return
    state = get_kill_switch_state()
    if state["kill_switch_active"] or state["m06_blocked"]:
        raise KillSwitchActiveError(
            f"Live execution blocked (kill_switch={state['kill_switch_active']}, "
            f"m06_blocked={state['m06_blocked']}, reason={state['reason']!r})"
        )


def guard_execution_data_origin(origin: str, context: str = "") -> str:
    """Reject SYNTHETIC, FALLBACK, or unknown data_origin in M05 execution paths."""
    if not isinstance(origin, str) or not origin.strip():
        raise DataOriginGuardError(f"Missing data_origin in {context or 'M05'}")
    normalized = origin.strip().upper()
    if normalized not in VALID_DATA_ORIGINS:
        raise DataOriginGuardError(f"Invalid data_origin {origin!r} in {context or 'M05'}")
    if normalized in EXECUTION_BLOCKED_ORIGINS:
        ctx = f" [{context}]" if context else ""
        raise DataOriginGuardError(
            f"Blocked{ctx}: data_origin={normalized!r} cannot enter M05 execution"
        )
    return normalized


def load_m01_env(env_path: Path | None = None) -> dict[str, str]:
    """Load key-value pairs from M01_Scraper/.env without mutating os.environ secrets."""
    target = env_path or (M01_ROOT / ".env")
    parsed: dict[str, str] = {}
    if not target.exists():
        return parsed
    for raw_line in target.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        parsed[key.strip()] = val.strip().strip('"').strip("'")
    return parsed


def check_brokerage_env(env_path: Path | None = None) -> dict[str, Any]:
    """Inspect M01 .env for live/paper trading API readiness without exposing secret values."""
    env = load_m01_env(env_path)
    kis_app_ready = bool(env.get("KIS_APP_KEY")) and bool(env.get("KIS_APP_SECRET"))
    kis_account_ready = bool(env.get("KIS_ACCOUNT_NO")) and bool(env.get("KIS_ACCOUNT_PRDT_CD"))
    kis_paper_acct_ready = bool(env.get("KIS_PAPER_ACCOUNT_NO"))
    trading_mode = env.get("KIS_TRADING_MODE", "paper") or "paper"

    brokers = {
        "KIS": {
            "app_credentials_set": kis_app_ready,
            "live_account_set": kis_account_ready,
            "paper_account_set": kis_paper_acct_ready,
            "trading_mode": trading_mode,
            "ready_for_paper": kis_app_ready and (kis_paper_acct_ready or kis_account_ready),
            "ready_for_live": kis_app_ready and kis_account_ready and trading_mode == "live",
        },
        "TOSS": {
            "app_credentials_set": bool(env.get("TOSS_CLIENT_ID")) and bool(env.get("TOSS_CLIENT_SECRET")),
            "ready_for_live": False,
            "note": "Auth/Cert client only; KIS is primary order router.",
        },
        "NHPLUG": {
            "app_credentials_set": bool(env.get("NHPLUG_APP_KEY")) and bool(env.get("NHPLUG_APP_SECRET")),
            "ready_for_live": False,
            "note": "Secondary broker placeholder.",
        },
        "KIWOOM": {
            "app_credentials_set": bool(env.get("KIWOOM_APP_KEY")) and bool(env.get("KIWOOM_SECRET_KEY")),
            "ready_for_live": False,
        },
        "KBSEC": {
            "app_credentials_set": bool(env.get("KBSEC_APP_KEY")) and bool(env.get("KBSEC_APP_SECRET")),
            "ready_for_live": False,
        },
    }
    return {
        "env_file": str(env_path or (M01_ROOT / ".env")),
        "primary_broker": "KIS",
        "brokers": brokers,
        "missing_for_live_kis": [
            k
            for k in ("KIS_APP_KEY", "KIS_APP_SECRET", "KIS_ACCOUNT_NO", "KIS_ACCOUNT_PRDT_CD")
            if not env.get(k)
        ],
    }
