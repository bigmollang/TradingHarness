"""TradingView Mid/Small-Cap Discovery Screener for M01_Scraper (zero dependencies).

Discovers mid- and small-cap equities in Korea (KRX/KOSDAQ) or US (NASDAQ/NYSE/AMEX)
within a bounded market-cap band and minimum liquidity floor.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_post_json, save_output

SCAN_URL_TEMPLATE = "https://scanner.tradingview.com/{market}/scan"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
}

MID_SMALL_COLUMNS = [
    "name",
    "description",
    "exchange",
    "sector",
    "currency",
    "close",
    "market_cap_basic",
    "average_volume_30d_calc",
    "price_earnings_ttm",
    "price_book_fq",
    "enterprise_value_ebitda_ttm",
    "return_on_equity",
    "return_on_invested_capital",
    "gross_margin",
    "operating_margin",
    "debt_to_equity",
    "beta_1_year",
    "Perf.1M",
    "Perf.3M",
    "Perf.6M",
    "Perf.Y",
    "SMA50",
    "SMA200",
    "Volatility.M",
    "price_earnings_growth_ttm",
    "earnings_per_share_diluted_yoy_growth_ttm",
    "earnings_per_share_diluted_yoy_growth_fq",
    "total_revenue_yoy_growth_ttm",
    "total_revenue_yoy_growth_fq",
]

MARKET_DEFAULTS = {
    "korea": {
        "exchanges": ["KRX", "KOSDAQ"],
        "min_cap": 100_000_000_000.0,  # 1,000억 KRW
        "max_cap": 3_000_000_000_000.0,  # 3조 KRW
        "min_adtv": 1_000_000_000.0,  # 10억 KRW/day
        "min_price": 1_000.0,
    },
    "america": {
        "exchanges": ["NASDAQ", "NYSE", "AMEX"],
        "min_cap": 100_000_000.0,  # $100M
        "max_cap": 5_000_000_000.0,  # $5B
        "min_adtv": 1_000_000.0,  # $1M/day
        "min_price": 2.0,
    },
    "japan": {
        "exchanges": ["TSE"],
        "min_cap": 15_000_000_000.0,  # 150억 JPY
        "max_cap": 700_000_000_000.0,  # 7,000억 JPY
        "min_adtv": 150_000_000.0,  # 1.5억 JPY/day
        "min_price": 200.0,
    },
    "hongkong": {
        "exchanges": ["HKEX"],
        "min_cap": 800_000_000.0,  # 8억 HKD
        "max_cap": 40_000_000_000.0,  # 400억 HKD
        "min_adtv": 5_000_000.0,  # 500만 HKD/day
        "min_price": 1.0,
    },
    "china": {
        "exchanges": ["SSE", "SZSE"],
        "min_cap": 1_000_000_000.0,  # 10억 CNY
        "max_cap": 40_000_000_000.0,  # 400억 CNY
        "min_adtv": 10_000_000.0,  # 1,000만 CNY/day
        "min_price": 2.0,
    },
    "uk": {
        "exchanges": ["LSE"],
        "min_cap": 80_000_000.0,  # £80M
        "max_cap": 4_000_000_000.0,  # £4B
        "min_adtv": 500_000.0,
        "min_price": 50.0,
    },
    "germany": {
        "exchanges": ["XETR", "FWB"],
        "min_cap": 100_000_000.0,  # €100M
        "max_cap": 5_000_000_000.0,  # €5B
        "min_adtv": 500_000.0,  # €500K/day
        "min_price": 2.0,
    },
}

SUPPORTED_MARKETS: tuple[str, ...] = tuple(MARKET_DEFAULTS.keys())


def scan_mid_small_caps(
    market: str = "korea",
    min_market_cap: float | None = None,
    max_market_cap: float | None = None,
    min_adtv: float | None = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Discover mid/small-cap stocks within [min_market_cap, max_market_cap] and liquidity floor."""
    mkt = market.lower()
    if mkt not in MARKET_DEFAULTS:
        raise ValueError(f"Unsupported market '{market}'. Choose one of: {list(SUPPORTED_MARKETS)}")

    cfg = MARKET_DEFAULTS[mkt]
    min_cap = min_market_cap if min_market_cap is not None else cfg["min_cap"]
    max_cap = max_market_cap if max_market_cap is not None else cfg["max_cap"]
    adtv_floor = min_adtv if min_adtv is not None else cfg["min_adtv"]

    payload = {
        "filter": [
            {"left": "exchange", "operation": "in_range", "right": cfg["exchanges"]},
            {"left": "type", "operation": "in_range", "right": ["stock"]},
            {"left": "close", "operation": "greater", "right": cfg["min_price"]},
            {"left": "market_cap_basic", "operation": "in_range", "right": [min_cap, max_cap]},
        ],
        "options": {"lang": "en"},
        "markets": [mkt],
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": MID_SMALL_COLUMNS,
        "sort": {"sortBy": "return_on_invested_capital", "sortOrder": "desc"},
        "range": [0, max(limit * 3, 60)],
    }

    url = SCAN_URL_TEMPLATE.format(market=mkt)
    resp = http_post_json(url, json_body=payload, headers=BROWSER_HEADERS)
    rows: list[dict[str, Any]] = []
    for item in resp.get("data", []):
        vals = item.get("d", [])
        row: dict[str, Any] = {"ticker": item.get("s")}
        for col, val in zip(MID_SMALL_COLUMNS, vals):
            row[col] = val
        close = float(row.get("close") or 0.0)
        avg_vol = float(row.get("average_volume_30d_calc") or 0.0)
        adtv = close * avg_vol
        row["adtv"] = round(adtv, 2)
        if adtv >= adtv_floor:
            rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="M01 Mid/Small-Cap Discovery Screener")
    parser.add_argument("--market", choices=list(SUPPORTED_MARKETS), default="korea")
    parser.add_argument("--min-cap", type=float, default=None)
    parser.add_argument("--max-cap", type=float, default=None)
    parser.add_argument("--min-adtv", type=float, default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--out", help="Optional output file (.json)")
    args = parser.parse_args()

    rows = scan_mid_small_caps(
        market=args.market,
        min_market_cap=args.min_cap,
        max_market_cap=args.max_cap,
        min_adtv=args.min_adtv,
        limit=args.limit,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
