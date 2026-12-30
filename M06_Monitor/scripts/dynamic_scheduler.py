"""Dynamic market monitoring scheduler for M06_Monitor.

Computes the next monitoring timestamp and dynamic interval by taking the
shorter of:
  1. Market volatility regime interval (normal / volatility_alert / event_surge)
  2. Strategy-required minimum interval (from M03_Strategy)

Always enforces:
  - Maximum monitoring gap <= 1 business day per exchange
  - Exchange-specific business days & holidays via M01_Scraper/scrapers/market_hours.py
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

from common import ensure_m01_on_path, load_config

MAX_MINUTES_CAP = 1440  # 1 calendar day upper bound; business-day check handles holidays

_INTERVAL_UNITS_MINUTES = {
    "m": 1,
    "h": 60,
    "d": 1440,
    "w": 10080,
    "mo": 43200,
}


def parse_interval_minutes(spec: str | int | float) -> int:
    """Parse an interval specification (e.g. '15m', '4h', '1d', '1w', or int minutes) into minutes."""
    if isinstance(spec, (int, float)):
        minutes = int(spec)
        if minutes <= 0:
            raise ValueError(f"Interval must be positive: {spec}")
        return minutes

    text = str(spec).strip().lower()
    if text.isdigit():
        minutes = int(text)
        if minutes <= 0:
            raise ValueError(f"Interval must be positive: {spec}")
        return minutes

    for unit in ("mo", "m", "h", "d", "w"):
        if text.endswith(unit):
            num_str = text[: -len(unit)].strip()
            value = float(num_str)
            if value <= 0:
                raise ValueError(f"Interval must be positive: {spec}")
            return max(1, int(round(value * _INTERVAL_UNITS_MINUTES[unit])))

    raise ValueError(f"Unsupported interval format: {spec!r}")


def _import_market_hours() -> Any:
    """Import M01_Scraper/scrapers/market_hours.py."""
    if not ensure_m01_on_path():
        raise ImportError("M01_Scraper/scrapers directory not found; cannot load market_hours.py")
    import market_hours  # type: ignore[import-not-found]
    return market_hours


def _next_business_day_check(now_kst: datetime, market: str, mh: Any) -> datetime:
    """Return the next business-day monitoring timestamp in KST (never skipping >1 business day)."""
    status = mh.get_market_status(market, now=now_kst)
    canonical = status["market"]

    # Map canonical market to its local timezone and regular close/open
    if canonical == "KRX":
        tz = mh.KST
        anchor_time = time(15, 35)  # Post-close review
    elif canonical == "US":
        tz = mh.ET
        anchor_time = time(16, 5)
    elif canonical == "JPX":
        tz = mh.JST
        anchor_time = time(15, 35)
    elif canonical == "LSE":
        tz = mh.LON
        anchor_time = time(16, 35)
    else:
        tz = mh.KST
        anchor_time = time(15, 35)

    now_local = now_kst.astimezone(tz)
    candidate = datetime.combine(now_local.date(), anchor_time, tzinfo=tz)
    if candidate <= now_local or not mh._is_business_day(candidate, canonical):
        candidate = datetime.combine(now_local.date() + timedelta(days=1), anchor_time, tzinfo=tz)
        while not mh._is_business_day(candidate, canonical):
            candidate += timedelta(days=1)

    return candidate.astimezone(mh.KST)


def compute_next_monitor(
    market: str = "KRX",
    regime: str = "normal",
    strategy_id: str | None = None,
    strategy_interval: str | int | None = None,
    reserve_order_pending: bool = False,
    now: datetime | None = None,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Compute dynamic monitoring interval and next check timestamp for a specific exchange."""
    cfg = load_config(config_path)
    mh = _import_market_hours()
    mon_cfg = cfg["monitoring"]

    now_kst = (
        now.astimezone(mh.KST)
        if now and now.tzinfo
        else (now.replace(tzinfo=mh.KST) if now else datetime.now(mh.KST))
    )

    regimes_cfg = mon_cfg["regimes"]
    regime_key = regime.strip().lower()
    if regime_key not in regimes_cfg:
        raise ValueError(f"Unknown regime {regime!r}. Expected one of: {list(regimes_cfg)}")

    # Reserve orders pending re-evaluation elevate normal regime to volatility_alert
    effective_regime = regime_key
    if reserve_order_pending and regime_key == "normal":
        effective_regime = "volatility_alert"

    regime_minutes = int(regimes_cfg[effective_regime]["default_interval_minutes"])

    # Resolve strategy-required interval (M03_Strategy)
    strategy_minutes: int | None = None
    if strategy_interval is not None:
        strategy_minutes = parse_interval_minutes(strategy_interval)
    elif strategy_id:
        strat_map = mon_cfg.get("strategy_default_intervals_minutes", {})
        if strategy_id.upper() in strat_map:
            strategy_minutes = int(strat_map[strategy_id.upper()])

    # Pick shorter of regime interval and strategy interval, clamped to max 1 business day
    candidates = [("regime:" + effective_regime, regime_minutes)]
    if strategy_minutes is not None:
        candidates.append(("strategy", strategy_minutes))

    driver, chosen_minutes = min(candidates, key=lambda x: x[1])
    capped_by_max_1bd = (chosen_minutes > MAX_MINUTES_CAP) or (
        strategy_minutes is not None and strategy_minutes > MAX_MINUTES_CAP and chosen_minutes >= MAX_MINUTES_CAP
    )
    if chosen_minutes > MAX_MINUTES_CAP:
        chosen_minutes = MAX_MINUTES_CAP

    market_status = mh.get_market_status(market, now=now_kst)
    canonical_market = market_status["market"]

    if chosen_minutes >= MAX_MINUTES_CAP:
        next_check_kst = _next_business_day_check(now_kst, canonical_market, mh)
        interval_label = "1 business day (max cap)"
        effective_minutes = max(1, int((next_check_kst - now_kst).total_seconds() // 60))
    else:
        raw_next = now_kst + timedelta(minutes=chosen_minutes)
        # If market is closed and it's a normal regime, still ensure we don't skip >1 business day
        next_check_kst = raw_next
        interval_label = f"{chosen_minutes}m"
        effective_minutes = chosen_minutes

    return {
        "market": canonical_market,
        "requested_market": market,
        "kst_now": now_kst.isoformat(timespec="seconds"),
        "requested_regime": regime_key,
        "effective_regime": effective_regime,
        "reserve_order_pending": reserve_order_pending,
        "strategy_id": strategy_id,
        "strategy_interval_minutes": strategy_minutes,
        "regime_interval_minutes": regime_minutes,
        "chosen_driver": driver,
        "capped_by_max_1_business_day": capped_by_max_1bd,
        "interval_minutes": effective_minutes,
        "interval_label": interval_label,
        "next_check_kst": next_check_kst.isoformat(timespec="seconds"),
        "market_status": market_status,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute M06_Monitor dynamic monitoring schedule.")
    parser.add_argument("--market", default="KRX", help="Market code (KRX, US, JPX, LSE, etc.)")
    parser.add_argument(
        "--regime",
        default="normal",
        choices=["normal", "volatility_alert", "event_surge"],
        help="Current market volatility regime",
    )
    parser.add_argument("--strategy-id", help="M03 strategy ID (e.g., SM01..SM05)")
    parser.add_argument("--strategy-interval", help="Strategy required interval (e.g., 15m, 1h, 1d, 1w)")
    parser.add_argument("--reserve-pending", action="store_true", help="Reserve order pending re-evaluation")
    parser.add_argument("--all-markets", action="store_true", help="Compute schedule for all supported markets")
    parser.add_argument("--demo", action="store_true", help="Run a demo across regimes and markets")
    args = parser.parse_args()

    if args.demo:
        out = {
            "krx_normal_weekly_strategy_clamped": compute_next_monitor("KRX", "normal", "SM01", "1w"),
            "us_volatility_alert": compute_next_monitor("US", "volatility_alert", "SM02"),
            "krx_event_surge": compute_next_monitor("KRX", "event_surge", "SM03"),
        }
    elif args.all_markets:
        cfg = load_config()
        out = {
            m: compute_next_monitor(
                market=m,
                regime=args.regime,
                strategy_id=args.strategy_id,
                strategy_interval=args.strategy_interval,
                reserve_order_pending=args.reserve_pending,
            )
            for m in cfg["monitoring"]["supported_markets"]
        }
    else:
        out = compute_next_monitor(
            market=args.market,
            regime=args.regime,
            strategy_id=args.strategy_id,
            strategy_interval=args.strategy_interval,
            reserve_order_pending=args.reserve_pending,
        )

    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
