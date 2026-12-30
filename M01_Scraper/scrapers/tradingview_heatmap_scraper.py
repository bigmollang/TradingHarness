"""TradingView Global & Country Stock Heatmap / Peer Comparison API scraper.

Endpoint: https://scanner.tradingview.com/{market}/scan
Supports global, country (america, korea, japan, china, germany, uk, etc.), and sector
stock heatmaps plus valuation/fundamental peer comparison without an API key.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_post_json, save_output

TRADINGVIEW_SCAN_BASE = "https://scanner.tradingview.com"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
}

HEATMAP_COLUMNS = [
    "name",
    "description",
    "exchange",
    "country",
    "sector",
    "industry",
    "currency",
    "close",
    "change",
    "volume",
    "market_cap_basic",
    "price_earnings_ttm",
    "price_book_fq",
    "return_on_equity",
    "dividend_yield_recent",
]


def fetch_heatmap_stocks(
    market: str = "america",
    sector: str | None = None,
    country: str | None = None,
    sort_by: str = "market_cap_basic",
    sort_order: str = "desc",
    min_market_cap: float | None = None,
    primary_only: bool = True,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Query TradingView scanner API for stocks with sector, country, and valuation metrics."""
    filters: list[dict[str, Any]] = [
        {"left": "type", "operation": "in_range", "right": ["stock", "dr"]},
        {"left": "market_cap_basic", "operation": "greater", "right": min_market_cap or 0},
    ]
    if primary_only:
        filters.append({"left": "is_primary", "operation": "equal", "right": True})
    if sector:
        filters.append({"left": "sector", "operation": "equal", "right": sector})
    if country:
        filters.append({"left": "country", "operation": "equal", "right": country})

    payload = {
        "filter": filters,
        "options": {"lang": "en"},
        "markets": [market],
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": HEATMAP_COLUMNS,
        "sort": {"sortBy": sort_by, "sortOrder": sort_order},
        "range": [0, limit],
    }

    url = f"{TRADINGVIEW_SCAN_BASE}/{market}/scan"
    resp = http_post_json(url, json_body=payload, headers=BROWSER_HEADERS, timeout=20)
    rows: list[dict[str, Any]] = []
    for item in resp.get("data", []):
        vals = item.get("d", [])
        row: dict[str, Any] = {"symbol": item.get("s")}
        for idx, col in enumerate(HEATMAP_COLUMNS):
            row[col] = vals[idx] if idx < len(vals) else None
        rows.append(row)
    return rows


def aggregate_sector_heatmap(stocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate stock rows into sector-level heatmap summary (market-cap weighted change)."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in stocks:
        sec = row.get("sector") or "Unknown"
        grouped[sec].append(row)

    summaries: list[dict[str, Any]] = []
    for sec, items in grouped.items():
        total_mcap = sum(float(i.get("market_cap_basic") or 0) for i in items)
        weighted_chg = (
            sum(float(i.get("market_cap_basic") or 0) * float(i.get("change") or 0) for i in items) / total_mcap
            if total_mcap > 0
            else 0.0
        )
        top_stock = max(items, key=lambda x: float(x.get("market_cap_basic") or 0))
        summaries.append(
            {
                "sector": sec,
                "stock_count": len(items),
                "total_market_cap": round(total_mcap, 2),
                "weighted_change_pct": round(weighted_chg, 4),
                "top_company": top_stock.get("name"),
                "top_company_change_pct": top_stock.get("change"),
            }
        )

    summaries.sort(key=lambda r: r["total_market_cap"], reverse=True)
    return summaries


def main() -> None:
    parser = argparse.ArgumentParser(description="TradingView Global/Country Stock Heatmap & Peer API scraper")

    common_parent = argparse.ArgumentParser(add_help=False)
    common_parent.add_argument(
        "--market",
        default="america",
        help="TradingView market scanner (e.g. global, america, korea, japan, china, germany, uk)",
    )
    common_parent.add_argument("--sector", help="Filter by TradingView sector (e.g. Electronic Technology)")
    common_parent.add_argument("--country", help="Filter by country name (useful with --market global)")
    common_parent.add_argument("--min-market-cap", type=float, help="Minimum market cap filter")
    common_parent.add_argument("--all-listings", action="store_true", help="Include secondary/cross-market listings")
    common_parent.add_argument("--limit", type=int, default=100)
    common_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_stocks = sub.add_parser("stocks", parents=[common_parent], help="Fetch stocks with sector & valuation metrics")
    p_stocks.add_argument("--sort-by", default="market_cap_basic", help="Sort field (market_cap_basic, change, volume)")
    p_stocks.add_argument("--sort-order", choices=["asc", "desc"], default="desc")

    sub.add_parser("sectors", parents=[common_parent], help="Aggregate stocks into a sector heatmap summary")

    args = parser.parse_args()
    stocks = fetch_heatmap_stocks(
        market=args.market,
        sector=args.sector,
        country=args.country,
        sort_by=getattr(args, "sort_by", "market_cap_basic"),
        sort_order=getattr(args, "sort_order", "desc"),
        min_market_cap=args.min_market_cap,
        primary_only=not args.all_listings,
        limit=args.limit,
    )

    if args.command == "sectors":
        output: Any = aggregate_sector_heatmap(stocks)
    else:
        output = stocks

    save_output(output, args.out)


if __name__ == "__main__":
    main()
