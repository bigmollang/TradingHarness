"""TradingView US Market Screener API scraper (zero external dependencies).

Endpoint: https://scanner.tradingview.com/america/scan
Supports filtering and sorting US equities/DRs by regular, pre-market, or post-market
movers, volume, and market cap without an API key.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_post_json, save_output

TRADINGVIEW_US_SCAN_URL = "https://scanner.tradingview.com/america/scan"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
}

SCAN_COLUMNS = [
    "name",
    "description",
    "exchange",
    "close",
    "change",
    "change_abs",
    "volume",
    "premarket_close",
    "premarket_change",
    "premarket_volume",
    "postmarket_close",
    "postmarket_change",
    "postmarket_volume",
    "market_cap_basic",
    "sector",
]

SESSION_SORT_FIELD = {
    "regular": "change",
    "premarket": "premarket_change",
    "postmarket": "postmarket_change",
    "volume": "volume",
    "market_cap": "market_cap_basic",
}


def scan_us_market(
    session: str = "regular",
    sort_order: str = "desc",
    exchanges: list[str] | None = None,
    min_price: float = 1.0,
    min_volume: int | None = None,
    min_market_cap: float | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Query TradingView US scanner API and return flattened stock rows."""
    if session not in SESSION_SORT_FIELD:
        raise ValueError(f"Unsupported session '{session}'. Choose from: {', '.join(SESSION_SORT_FIELD)}")

    target_exchanges = exchanges or ["NASDAQ", "NYSE", "AMEX"]
    filters: list[dict[str, Any]] = [
        {"left": "exchange", "operation": "in_range", "right": target_exchanges},
        {"left": "type", "operation": "in_range", "right": ["stock", "dr"]},
        {"left": "close", "operation": "greater", "right": min_price},
    ]

    effective_min_vol = min_volume
    if effective_min_vol is None:
        effective_min_vol = 10_000 if session in ("premarket", "postmarket") else 500_000

    if effective_min_vol > 0:
        if session == "premarket":
            vol_field = "premarket_volume"
        elif session == "postmarket":
            vol_field = "postmarket_volume"
        else:
            vol_field = "volume"
        filters.append({"left": vol_field, "operation": "greater", "right": effective_min_vol})

    if min_market_cap is not None and min_market_cap > 0:
        filters.append({"left": "market_cap_basic", "operation": "greater", "right": min_market_cap})

    payload = {
        "filter": filters,
        "options": {"lang": "en"},
        "markets": ["america"],
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": SCAN_COLUMNS,
        "sort": {"sortBy": SESSION_SORT_FIELD[session], "sortOrder": sort_order},
        "range": [0, limit],
    }

    resp = http_post_json(TRADINGVIEW_US_SCAN_URL, json_body=payload, headers=BROWSER_HEADERS)
    rows: list[dict[str, Any]] = []
    for item in resp.get("data") or []:
        values = item.get("d") or []
        row: dict[str, Any] = {"ticker": item.get("s")}
        for idx, col in enumerate(SCAN_COLUMNS):
            row[col] = values[idx] if idx < len(values) else None
        rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="TradingView US Market Screener API scraper")
    parser.add_argument(
        "--session",
        choices=list(SESSION_SORT_FIELD.keys()),
        default="regular",
        help="Sort target: regular (change%%), premarket, postmarket, volume, market_cap",
    )
    parser.add_argument(
        "--sort-order",
        choices=["desc", "asc"],
        default="desc",
        help="Sort direction (desc=gainers/highest, asc=losers/lowest)",
    )
    parser.add_argument(
        "--exchanges",
        default="NASDAQ,NYSE,AMEX",
        help="Comma-separated exchanges (default: NASDAQ,NYSE,AMEX)",
    )
    parser.add_argument("--min-price", type=float, default=1.0, help="Minimum close price in USD (default: 1.0)")
    parser.add_argument(
        "--min-volume",
        type=int,
        default=None,
        help="Minimum volume (defaults: 10000 for pre/postmarket, 500000 for regular)",
    )
    parser.add_argument("--min-market-cap", type=float, default=None, help="Minimum market cap in USD")
    parser.add_argument("--limit", type=int, default=20, help="Number of results to return (default: 20)")
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    exchanges = [e.strip().upper() for e in args.exchanges.split(",") if e.strip()]
    rows = scan_us_market(
        session=args.session,
        sort_order=args.sort_order,
        exchanges=exchanges,
        min_price=args.min_price,
        min_volume=args.min_volume,
        min_market_cap=args.min_market_cap,
        limit=args.limit,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
