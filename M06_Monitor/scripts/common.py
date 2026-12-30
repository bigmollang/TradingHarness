"""Shared utilities for M06_Monitor scripts."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

MODULE_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_PARENT = MODULE_ROOT.parent
M01_SCRAPERS_DIR = WORKSPACE_PARENT / "M01_Scraper" / "scrapers"
DEFAULT_CONFIG_PATH = MODULE_ROOT / "monitor_config.json"


def load_json(path: Path, default: Any = None) -> Any:
    """Load JSON from path, returning default if file does not exist."""
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> Path:
    """Write JSON to path with UTF-8 encoding, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load monitor_config.json."""
    path = config_path or DEFAULT_CONFIG_PATH
    cfg = load_json(path)
    if cfg is None:
        raise FileNotFoundError(f"Missing monitor config: {path}")
    return cfg


VALID_DATA_ORIGINS: frozenset[str] = frozenset({"LIVE", "CACHE", "SYNTHETIC", "FALLBACK"})
EVALUATION_BLOCKED_ORIGINS: frozenset[str] = frozenset({"SYNTHETIC", "FALLBACK"})


class DataOriginGuardError(ValueError):
    """Raised when SYNTHETIC/FALLBACK or invalid data_origin reaches M06 evaluation/upgrade."""


def guard_evaluation_data_origin(origin: str, context: str = "") -> str:
    """Reject SYNTHETIC, FALLBACK, or unknown data_origin in M06 evaluation/upgrade paths."""
    if not isinstance(origin, str) or not origin.strip():
        raise DataOriginGuardError(f"Missing data_origin in {context or 'M06'}")
    normalized = origin.strip().upper()
    if normalized not in VALID_DATA_ORIGINS:
        raise DataOriginGuardError(f"Invalid data_origin {origin!r} in {context or 'M06'}")
    if normalized in EVALUATION_BLOCKED_ORIGINS:
        ctx = f" [{context}]" if context else ""
        raise DataOriginGuardError(
            f"Blocked{ctx}: data_origin={normalized!r} cannot enter M06 evaluation/upgrade"
        )
    return normalized


def ensure_m01_on_path() -> bool:
    """Add M01_Scraper/scrapers to sys.path if present. Returns True if available."""
    if M01_SCRAPERS_DIR.is_dir():
        dir_str = str(M01_SCRAPERS_DIR)
        if dir_str not in sys.path:
            sys.path.insert(0, dir_str)
        return True
    return False
