"""Lessons Learned & Missed Surge Memory manager for M06_Monitor.

Maintains:
  - memory/lessons_learned.json: gain_factors, loss_factors, conflict_resolutions
  - memory/missed_surges.json: missed surging assets & T-5 ~ T-60 leading factor reverse-tracing
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from common import MODULE_ROOT, load_json, save_json

LESSONS_PATH = MODULE_ROOT / "memory" / "lessons_learned.json"
MISSED_SURGES_PATH = MODULE_ROOT / "memory" / "missed_surges.json"

RESOLUTION_STRATEGIES = {
    "regime_separation",
    "composite_filter",
    "weight_sizing_adjustment",
    "strategy_scope_limit",
}


def _load_lessons(path: Path | None = None) -> dict[str, Any]:
    target = path or LESSONS_PATH
    data = load_json(target)
    if data is None:
        return {"schema_version": "1.0.0", "gain_factors": [], "loss_factors": [], "conflict_resolutions": []}
    return data


def record_lesson(
    factor_type: str,
    factor_key: str,
    trade_id: str,
    strategy_id: str,
    regime: str,
    description: str,
    data_sources: list[str] | None = None,
    indicators: list[str] | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Record a gain or loss factor without deleting prior conflicting entries."""
    if factor_type not in {"gain", "loss"}:
        raise ValueError(f"factor_type must be 'gain' or 'loss', got {factor_type!r}")

    target = path or LESSONS_PATH
    store = _load_lessons(target)
    bucket = "gain_factors" if factor_type == "gain" else "loss_factors"

    entry = {
        "factor_key": factor_key.strip(),
        "trade_id": trade_id,
        "strategy_id": strategy_id,
        "regime": regime,
        "description": description,
        "data_sources": data_sources or [],
        "indicators": indicators or [],
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    store[bucket].append(entry)
    save_json(target, store)
    return entry


def detect_conflicts(path: Path | None = None) -> list[dict[str, Any]]:
    """Find factor_keys that appear in both gain_factors and loss_factors."""
    store = _load_lessons(path)
    gains_by_key: dict[str, list[dict[str, Any]]] = {}
    losses_by_key: dict[str, list[dict[str, Any]]] = {}

    for item in store.get("gain_factors", []):
        gains_by_key.setdefault(item["factor_key"], []).append(item)
    for item in store.get("loss_factors", []):
        losses_by_key.setdefault(item["factor_key"], []).append(item)

    resolved_keys = {r["factor_key"] for r in store.get("conflict_resolutions", [])}
    conflicts = []
    for key in sorted(set(gains_by_key) & set(losses_by_key)):
        conflicts.append({
            "factor_key": key,
            "gain_count": len(gains_by_key[key]),
            "loss_count": len(losses_by_key[key]),
            "gain_trades": [x["trade_id"] for x in gains_by_key[key]],
            "loss_trades": [x["trade_id"] for x in losses_by_key[key]],
            "has_resolution": key in resolved_keys,
        })
    return conflicts


def resolve_conflict(
    factor_key: str,
    resolution_strategy: str,
    rule_summary: str,
    allowed_regimes: list[str] | None = None,
    required_filters: list[str] | None = None,
    allowed_strategies: list[str] | None = None,
    weight_multiplier: float | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Record a conflict resolution strategy for a factor appearing in both gains and losses."""
    if resolution_strategy not in RESOLUTION_STRATEGIES:
        raise ValueError(
            f"Invalid resolution_strategy {resolution_strategy!r}. Must be one of {sorted(RESOLUTION_STRATEGIES)}"
        )

    target = path or LESSONS_PATH
    store = _load_lessons(target)
    resolution = {
        "factor_key": factor_key.strip(),
        "resolution_strategy": resolution_strategy,
        "rule_summary": rule_summary,
        "parameters": {
            "allowed_regimes": allowed_regimes or [],
            "required_filters": required_filters or [],
            "allowed_strategies": allowed_strategies or [],
            "weight_multiplier": weight_multiplier,
        },
        "resolved_at": datetime.now().isoformat(timespec="seconds"),
    }
    store["conflict_resolutions"].append(resolution)
    save_json(target, store)
    return resolution


def record_missed_surge(
    missed_surge_id: str,
    ticker: str,
    surge_date: str,
    surge_return_pct: float,
    lookback_window: str = "T-5 ~ T-60",
    pre_surge_signals: list[str] | None = None,
    proposed_new_sources: list[str] | None = None,
    proposed_new_indicators: list[str] | None = None,
    threshold_adjustments: list[str] | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Record a missed surging asset and its T-5 ~ T-60 reverse-traced leading factors."""
    target = path or MISSED_SURGES_PATH
    store = load_json(target) or {"schema_version": "1.0.0", "missed_surges": []}

    entry = {
        "missed_surge_id": missed_surge_id,
        "tag": "MISSED_SURGE_ANALYSIS",
        "ticker": ticker,
        "surge_date": surge_date[:10],
        "surge_return_pct": round(surge_return_pct, 2),
        "lookback_window": lookback_window,
        "pre_surge_signals": pre_surge_signals or [],
        "leading_factor_recommendations": {
            "new_data_sources": proposed_new_sources or [],
            "new_indicators": proposed_new_indicators or [],
            "screening_threshold_adjustments": threshold_adjustments or [],
        },
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    store["missed_surges"].append(entry)
    save_json(target, store)
    return entry


def main() -> None:
    parser = argparse.ArgumentParser(description="M06_Monitor lessons learned & missed surge memory.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_rec = sub.add_parser("record-lesson", help="Record a gain or loss factor")
    p_rec.add_argument("--type", dest="factor_type", required=True, choices=["gain", "loss"])
    p_rec.add_argument("--factor-key", required=True)
    p_rec.add_argument("--trade-id", required=True)
    p_rec.add_argument("--strategy-id", required=True)
    p_rec.add_argument("--regime", default="normal")
    p_rec.add_argument("--description", required=True)
    p_rec.add_argument("--data-sources", nargs="*", default=[])
    p_rec.add_argument("--indicators", nargs="*", default=[])

    sub.add_parser("detect-conflicts", help="List factors appearing in both gain and loss")

    p_res = sub.add_parser("resolve-conflict", help="Record a resolution for a conflicting factor")
    p_res.add_argument("--factor-key", required=True)
    p_res.add_argument("--strategy", required=True, choices=sorted(RESOLUTION_STRATEGIES))
    p_res.add_argument("--rule-summary", required=True)
    p_res.add_argument("--allowed-regimes", nargs="*", default=[])
    p_res.add_argument("--required-filters", nargs="*", default=[])
    p_res.add_argument("--allowed-strategies", nargs="*", default=[])
    p_res.add_argument("--weight-multiplier", type=float, default=None)

    p_ms = sub.add_parser("record-missed-surge", help="Record a missed surge reverse-trace analysis")
    p_ms.add_argument("--id", dest="missed_surge_id", required=True)
    p_ms.add_argument("--ticker", required=True)
    p_ms.add_argument("--surge-date", required=True)
    p_ms.add_argument("--surge-return-pct", type=float, required=True)
    p_ms.add_argument("--signals", nargs="*", default=[])
    p_ms.add_argument("--new-sources", nargs="*", default=[])
    p_ms.add_argument("--new-indicators", nargs="*", default=[])
    p_ms.add_argument("--thresholds", nargs="*", default=[])

    args = parser.parse_args()
    if args.command == "record-lesson":
        res = record_lesson(
            factor_type=args.factor_type,
            factor_key=args.factor_key,
            trade_id=args.trade_id,
            strategy_id=args.strategy_id,
            regime=args.regime,
            description=args.description,
            data_sources=args.data_sources,
            indicators=args.indicators,
        )
    elif args.command == "detect-conflicts":
        res = detect_conflicts()
    elif args.command == "resolve-conflict":
        res = resolve_conflict(
            factor_key=args.factor_key,
            resolution_strategy=args.strategy,
            rule_summary=args.rule_summary,
            allowed_regimes=args.allowed_regimes,
            required_filters=args.required_filters,
            allowed_strategies=args.allowed_strategies,
            weight_multiplier=args.weight_multiplier,
        )
    elif args.command == "record-missed-surge":
        res = record_missed_surge(
            missed_surge_id=args.missed_surge_id,
            ticker=args.ticker,
            surge_date=args.surge_date,
            surge_return_pct=args.surge_return_pct,
            pre_surge_signals=args.signals,
            proposed_new_sources=args.new_sources,
            proposed_new_indicators=args.new_indicators,
            threshold_adjustments=args.thresholds,
        )
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
