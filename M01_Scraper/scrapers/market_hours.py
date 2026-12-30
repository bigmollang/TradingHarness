"""Pre-emptive trading market hours & session checker for M01_Scraper.

Determines whether major global equity/ETF markets (KRX, US, JPX, LSE) are
currently open, in extended/daytime sessions, or closed, and computes the next
regular market open timestamp in KST for reservation order scheduling.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, time, timedelta, timezone, tzinfo
from typing import Any


def _nth_sunday(year: int, month: int, n: int) -> datetime:
    first = datetime(year, month, 1)
    offset = (6 - first.weekday()) % 7
    return first + timedelta(days=offset + (n - 1) * 7)


def _last_sunday(year: int, month: int) -> datetime:
    if month == 12:
        last = datetime(year, 12, 31)
    else:
        last = datetime(year, month + 1, 1) - timedelta(days=1)
    offset = (last.weekday() + 1) % 7
    return last - timedelta(days=offset)


class _USEasternTZ(tzinfo):
    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=-4 if self._is_dst(dt) else -5)

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1 if self._is_dst(dt) else 0)

    def tzname(self, dt: datetime | None) -> str:
        return "EDT" if self._is_dst(dt) else "EST"

    def _is_dst(self, dt: datetime | None) -> bool:
        if dt is None:
            return False
        start = _nth_sunday(dt.year, 3, 2).replace(hour=2)
        end = _nth_sunday(dt.year, 11, 1).replace(hour=2)
        naive = dt.replace(tzinfo=None)
        return start <= naive < end


class _LondonTZ(tzinfo):
    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1 if self._is_dst(dt) else 0)

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1 if self._is_dst(dt) else 0)

    def tzname(self, dt: datetime | None) -> str:
        return "BST" if self._is_dst(dt) else "GMT"

    def _is_dst(self, dt: datetime | None) -> bool:
        if dt is None:
            return False
        start = _last_sunday(dt.year, 3).replace(hour=1)
        end = _last_sunday(dt.year, 10).replace(hour=1)
        naive = dt.replace(tzinfo=None)
        return start <= naive < end


KST = timezone(timedelta(hours=9), name="KST")
JST = timezone(timedelta(hours=9), name="JST")
ET: tzinfo = _USEasternTZ()
LON: tzinfo = _LondonTZ()

# Fixed / known non-trading dates (MM-DD) as baseline guard; exchange-specific
# holiday calendars can be extended here.
COMMON_HOLIDAYS_MMDD: dict[str, set[str]] = {
    "KRX": {"01-01", "03-01", "05-01", "05-05", "06-06", "08-15", "10-03", "10-09", "12-25", "12-31"},
    "US": {"01-01", "07-04", "12-25"},
    "JPX": {"01-01", "01-02", "01-03", "12-31"},
    "LSE": {"01-01", "12-25", "12-26"},
}

MARKET_ALIASES: dict[str, str] = {
    "KRX": "KRX",
    "KOSPI": "KRX",
    "KOSDAQ": "KRX",
    "KONEX": "KRX",
    "KR_ETF_EQUITY": "KRX",
    "KR_ETF_OVERSEAS": "KRX",
    "US": "US",
    "NASD": "US",
    "NASDAQ": "US",
    "NYSE": "US",
    "AMEX": "US",
    "US_STOCK": "US",
    "US_ETF": "US",
    "JPX": "JPX",
    "TSE": "JPX",
    "LSE": "LSE",
}


def normalize_market(market: str) -> str:
    key = market.strip().upper()
    return MARKET_ALIASES.get(key, key)


def _is_business_day(dt_local: datetime, canonical_market: str) -> bool:
    if dt_local.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    mmdd = dt_local.strftime("%m-%d")
    return mmdd not in COMMON_HOLIDAYS_MMDD.get(canonical_market, set())


def _next_open_dt(
    now_local: datetime,
    open_time: time,
    canonical_market: str,
) -> datetime:
    candidate = datetime.combine(now_local.date(), open_time, tzinfo=now_local.tzinfo)
    if candidate <= now_local or not _is_business_day(candidate, canonical_market):
        candidate = datetime.combine(now_local.date() + timedelta(days=1), open_time, tzinfo=now_local.tzinfo)
        while not _is_business_day(candidate, canonical_market):
            candidate += timedelta(days=1)
    return candidate


def get_market_status(market: str, now: datetime | None = None) -> dict[str, Any]:
    """Check whether a trading market is currently open and return next open time."""
    canonical = normalize_market(market)
    now_kst = (now.astimezone(KST) if now and now.tzinfo else (now.replace(tzinfo=KST) if now else datetime.now(KST)))

    if canonical == "KRX":
        now_local = now_kst
        biz = _is_business_day(now_local, "KRX")
        t = now_local.time()
        reg_open = biz and (time(9, 0) <= t < time(15, 30))
        ext_open = biz and ((time(8, 30) <= t < time(9, 0)) or (time(15, 40) <= t < time(18, 0)))
        daytime_open = False
        session = "REGULAR" if reg_open else ("EXTENDED" if ext_open else "CLOSED")
        next_open = now_local if reg_open else _next_open_dt(now_local, time(9, 0), "KRX")

    elif canonical == "US":
        now_local = now_kst.astimezone(ET)
        biz = _is_business_day(now_local, "US")
        t = now_local.time()
        reg_open = biz and (time(9, 30) <= t < time(16, 0))
        pre_open = biz and (time(4, 0) <= t < time(9, 30))
        after_open = biz and (time(16, 0) <= t < time(20, 0))
        ext_open = pre_open or after_open
        # KIS US Daytime trading: 10:00-18:00 KST on US business days (Mon-Fri)
        daytime_open = _is_business_day(now_kst, "US") and (time(10, 0) <= now_kst.time() < time(18, 0))
        if reg_open:
            session = "REGULAR"
        elif pre_open:
            session = "PRE_MARKET"
        elif after_open:
            session = "AFTER_MARKET"
        elif daytime_open:
            session = "DAYTIME"
        else:
            session = "CLOSED"
        next_open = now_local if reg_open else _next_open_dt(now_local, time(9, 30), "US")

    elif canonical == "JPX":
        now_local = now_kst.astimezone(JST)
        biz = _is_business_day(now_local, "JPX")
        t = now_local.time()
        reg_open = biz and ((time(9, 0) <= t < time(11, 30)) or (time(12, 30) <= t < time(15, 30)))
        ext_open = False
        daytime_open = False
        session = "REGULAR" if reg_open else "CLOSED"
        next_open = now_local if reg_open else _next_open_dt(now_local, time(9, 0), "JPX")

    elif canonical == "LSE":
        now_local = now_kst.astimezone(LON)
        biz = _is_business_day(now_local, "LSE")
        t = now_local.time()
        reg_open = biz and (time(8, 0) <= t < time(16, 30))
        ext_open = False
        daytime_open = False
        session = "REGULAR" if reg_open else "CLOSED"
        next_open = now_local if reg_open else _next_open_dt(now_local, time(8, 0), "LSE")

    else:
        raise ValueError(f"Unsupported market: {market}")

    next_open_kst = next_open.astimezone(KST)
    minutes_until_open = 0 if reg_open else max(0, int((next_open_kst - now_kst).total_seconds() // 60))
    recommended_order_mode = "REGULAR" if reg_open else ("DAYTIME" if daytime_open else "RESERVE")

    return {
        "market": canonical,
        "requested_market": market,
        "kst_time": now_kst.isoformat(timespec="seconds"),
        "local_time": now_local.isoformat(timespec="seconds"),
        "is_regular_open": reg_open,
        "is_extended_open": ext_open,
        "is_daytime_open": daytime_open,
        "is_tradable_now": reg_open or ext_open,
        "session": session,
        "recommended_order_mode": recommended_order_mode,
        "next_open_kst": next_open_kst.isoformat(timespec="seconds"),
        "minutes_until_open": minutes_until_open,
    }


def check_all_markets(now: datetime | None = None) -> dict[str, Any]:
    """Return status for all major markets (KRX, US, JPX, LSE)."""
    return {m: get_market_status(m, now=now) for m in ("KRX", "US", "JPX", "LSE")}


def main() -> None:
    parser = argparse.ArgumentParser(description="Check major trading market operating status.")
    parser.add_argument("--market", help="Market or exchange code (KRX, US, NASD, NYSE, JPX, LSE)")
    parser.add_argument("--all", action="store_true", help="Check all supported markets")
    args = parser.parse_args()

    if args.all or not args.market:
        res: Any = check_all_markets()
    else:
        res = get_market_status(args.market)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
