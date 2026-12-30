"""Recursive upgrade manager for M06_Monitor.

Manages evidence-linked upgrade proposals targeting M01_Scraper, M02_Analyzer,
M03_Strategy, and M06_Monitor itself.

Enforces upgrade discipline:
  1. Evidence link required (trade_id, settlement_id, or missed_surge_id).
  2. No intraday overwrites (blocked if any target market is in REGULAR session).
  3. Out-of-Sample (OOS) + Backtest validation required before applying.
  4. Version bump + previous snapshot saved for instant rollback.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from common import (
    MODULE_ROOT,
    ensure_m01_on_path,
    guard_evaluation_data_origin,
    load_config,
    load_json,
    save_json,
)

PROPOSALS_PATH = MODULE_ROOT / "upgrades" / "proposals.json"
CHANGELOG_PATH = MODULE_ROOT / "upgrades" / "changelog.json"
VALID_TARGETS = {"M01_Scraper", "M02_Analyzer", "M03_Strategy", "M06_Monitor"}


def _bump_patch(version: str) -> str:
    parts = version.lstrip("v").split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return "1.0.1"
    major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])
    return f"{major}.{minor}.{patch + 1}"


def create_proposal(
    proposal_id: str,
    target_module: str,
    title: str,
    change_summary: str,
    evidence_ids: list[str],
    previous_snapshot: dict[str, Any] | None = None,
    proposed_patch: dict[str, Any] | None = None,
    proposals_path: Path | None = None,
    data_origin: str = "LIVE",
) -> dict[str, Any]:
    """Create a new recursive upgrade proposal with mandatory evidence IDs."""
    normalized_origin = guard_evaluation_data_origin(data_origin, context=f"M06.create_proposal:{proposal_id}")
    if target_module not in VALID_TARGETS:
        raise ValueError(f"Invalid target_module {target_module!r}. Must be one of {sorted(VALID_TARGETS)}")
    if not evidence_ids:
        raise ValueError("Upgrade proposal MUST include at least one evidence_id (trade_id / missed_surge_id / settlement_id)")

    p_path = proposals_path or PROPOSALS_PATH
    store = load_json(p_path) or {"schema_version": "1.0.0", "proposals": []}
    if any(p["proposal_id"] == proposal_id for p in store["proposals"]):
        raise ValueError(f"Duplicate proposal_id: {proposal_id}")

    proposal = {
        "proposal_id": proposal_id,
        "data_origin": normalized_origin,
        "target_module": target_module,
        "title": title,
        "change_summary": change_summary,
        "evidence_ids": evidence_ids,
        "previous_snapshot": previous_snapshot or {},
        "proposed_patch": proposed_patch or {},
        "validation": {
            "oos_passed": False,
            "backtest_passed": False,
            "validation_notes": "",
        },
        "status": "proposed",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    store["proposals"].append(proposal)
    save_json(p_path, store)
    return proposal


def record_validation(
    proposal_id: str,
    oos_passed: bool,
    backtest_passed: bool,
    validation_notes: str = "",
    proposals_path: Path | None = None,
) -> dict[str, Any]:
    """Record Out-of-Sample and backtest validation results for a proposal."""
    p_path = proposals_path or PROPOSALS_PATH
    store = load_json(p_path) or {"schema_version": "1.0.0", "proposals": []}
    for prop in store["proposals"]:
        if prop["proposal_id"] == proposal_id:
            prop["validation"] = {
                "oos_passed": bool(oos_passed),
                "backtest_passed": bool(backtest_passed),
                "validation_notes": validation_notes,
                "validated_at": datetime.now().isoformat(timespec="seconds"),
            }
            prop["status"] = "validated" if (oos_passed and backtest_passed) else "rejected"
            save_json(p_path, store)
            return prop
    raise KeyError(f"Proposal not found: {proposal_id}")


def compute_snapshot_hash(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hash for upgrade snapshots and patches."""
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _any_market_regular_open() -> bool:
    """Check if KRX or US regular session is currently open via M01 market_hours (fail-close)."""
    if not ensure_m01_on_path():
        return True
    try:
        import market_hours  # type: ignore[import-not-found]

        statuses = market_hours.check_all_markets()
        return any(s.get("is_regular_open", False) for s in statuses.values())
    except Exception:
        return True


def apply_proposal(
    proposal_id: str,
    force_after_hours: bool = False,
    proposals_path: Path | None = None,
    changelog_path: Path | None = None,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Apply a validated proposal, bump target module version, and record rollback snapshot."""
    cfg = load_config(config_path)
    up_cfg = cfg["upgrades"]

    if not up_cfg.get("allow_intraday_overwrite", False) and not force_after_hours:
        if _any_market_regular_open():
            raise RuntimeError("Intraday overwrite forbidden: a major market is currently in REGULAR session.")

    p_path = proposals_path or PROPOSALS_PATH
    c_path = changelog_path or CHANGELOG_PATH
    p_store = load_json(p_path) or {"schema_version": "1.0.0", "proposals": []}
    c_store = load_json(c_path) or {
        "schema_version": "1.0.0",
        "module_versions": {m: "1.0.0" for m in sorted(VALID_TARGETS)},
        "history": [],
    }

    target_prop = None
    for prop in p_store["proposals"]:
        if prop["proposal_id"] == proposal_id:
            target_prop = prop
            break
    if target_prop is None:
        raise KeyError(f"Proposal not found: {proposal_id}")

    val = target_prop["validation"]
    if up_cfg.get("require_oos_and_backtest", True) and not (val.get("oos_passed") and val.get("backtest_passed")):
        raise RuntimeError(f"Proposal {proposal_id} has not passed both OOS and backtest validation.")

    mod = target_prop["target_module"]
    prev_ver = c_store["module_versions"].get(mod, "1.0.0")
    new_ver = _bump_patch(prev_ver)
    c_store["module_versions"][mod] = new_ver

    prev_snapshot = target_prop.get("previous_snapshot", {})
    patch_payload = target_prop.get("proposed_patch", {})
    prev_hash = compute_snapshot_hash(prev_snapshot)
    patch_hash = compute_snapshot_hash(patch_payload)

    changelog_entry = {
        "action": "apply",
        "proposal_id": proposal_id,
        "target_module": mod,
        "previous_version": prev_ver,
        "new_version": new_ver,
        "evidence_ids": target_prop["evidence_ids"],
        "previous_snapshot": prev_snapshot,
        "previous_snapshot_hash": prev_hash,
        "applied_patch_hash": patch_hash,
        "applied_at": datetime.now().isoformat(timespec="seconds"),
    }
    c_store["history"].append(changelog_entry)
    target_prop["status"] = "applied"
    target_prop["applied_version"] = new_ver

    save_json(p_path, p_store)
    save_json(c_path, c_store)
    return changelog_entry


def rollback_proposal(
    proposal_id: str,
    reason: str = "Performance degradation after upgrade",
    proposals_path: Path | None = None,
    changelog_path: Path | None = None,
) -> dict[str, Any]:
    """Rollback an applied proposal using its saved previous_version and snapshot."""
    p_path = proposals_path or PROPOSALS_PATH
    c_path = changelog_path or CHANGELOG_PATH
    p_store = load_json(p_path) or {"schema_version": "1.0.0", "proposals": []}
    c_store = load_json(c_path) or {"schema_version": "1.0.0", "module_versions": {}, "history": []}

    apply_entry = None
    for entry in reversed(c_store.get("history", [])):
        if entry.get("proposal_id") == proposal_id and entry.get("action") == "apply":
            apply_entry = entry
            break
    if apply_entry is None:
        raise KeyError(f"No applied changelog entry found for proposal_id: {proposal_id}")

    mod = apply_entry["target_module"]
    restored_ver = apply_entry["previous_version"]
    current_ver = c_store["module_versions"].get(mod, apply_entry["new_version"])
    expected_hash = apply_entry.get("previous_snapshot_hash")
    actual_hash = compute_snapshot_hash(apply_entry["previous_snapshot"])
    if expected_hash and expected_hash != actual_hash:
        raise RuntimeError(
            f"Snapshot integrity check failed for {proposal_id}: expected {expected_hash}, got {actual_hash}"
        )
    c_store["module_versions"][mod] = restored_ver

    rollback_entry = {
        "action": "rollback",
        "proposal_id": proposal_id,
        "target_module": mod,
        "reverted_from_version": current_ver,
        "restored_version": restored_ver,
        "restored_snapshot": apply_entry["previous_snapshot"],
        "restored_snapshot_hash": actual_hash,
        "reason": reason,
        "rolled_back_at": datetime.now().isoformat(timespec="seconds"),
    }
    c_store["history"].append(rollback_entry)

    for prop in p_store.get("proposals", []):
        if prop["proposal_id"] == proposal_id:
            prop["status"] = "rolled_back"

    save_json(p_path, p_store)
    save_json(c_path, c_store)
    return rollback_entry


def main() -> None:
    parser = argparse.ArgumentParser(description="M06_Monitor recursive upgrade manager.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("propose", help="Create a recursive upgrade proposal")
    p_create.add_argument("--id", dest="proposal_id", required=True)
    p_create.add_argument("--target", required=True, choices=sorted(VALID_TARGETS))
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--summary", required=True)
    p_create.add_argument("--evidence", nargs="+", required=True)

    p_val = sub.add_parser("validate", help="Record OOS and backtest validation")
    p_val.add_argument("--id", dest="proposal_id", required=True)
    p_val.add_argument("--oos-passed", action="store_true")
    p_val.add_argument("--backtest-passed", action="store_true")
    p_val.add_argument("--notes", default="")

    p_app = sub.add_parser("apply", help="Apply a validated proposal")
    p_app.add_argument("--id", dest="proposal_id", required=True)
    p_app.add_argument("--force-after-hours", action="store_true")

    p_rb = sub.add_parser("rollback", help="Rollback an applied proposal")
    p_rb.add_argument("--id", dest="proposal_id", required=True)
    p_rb.add_argument("--reason", default="Performance degradation")

    args = parser.parse_args()
    if args.command == "propose":
        res = create_proposal(
            proposal_id=args.proposal_id,
            target_module=args.target,
            title=args.title,
            change_summary=args.summary,
            evidence_ids=args.evidence,
        )
    elif args.command == "validate":
        res = record_validation(
            proposal_id=args.proposal_id,
            oos_passed=args.oos_passed,
            backtest_passed=args.backtest_passed,
            validation_notes=args.notes,
        )
    elif args.command == "apply":
        res = apply_proposal(
            proposal_id=args.proposal_id,
            force_after_hours=args.force_after_hours,
        )
    elif args.command == "rollback":
        res = rollback_proposal(
            proposal_id=args.proposal_id,
            reason=args.reason,
        )
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
