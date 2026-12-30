"""Global market quote & chart DB scraper (zero external dependencies).

Supports:
1. Yahoo Finance Chart & Search JSON API (global equities, ETFs, indices, FX, commodities, crypto)
2. TradingView Global Scanner API (batch multi-market quotes & technicals)
3. Frankfurter / ECB FX API (official daily & historical foreign exchange rates)
4. CoinGecko Public API (crypto market snapshots & historical price charts)

Note on HTML-protected sites:
Sites such as Investing.com (Cloudflare 403), Google Finance (JS verification),
Nasdaq API (Akamai timeout), and Stooq (HTML challenge) block direct HTTP scraping.
This script uses the accessible JSON endpoints above as reliable, dependency-free alternatives.
"""

from __future__ import annotations

import argparse
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, http_post_json, save_output

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart"
YAHOO_SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"
TRADINGVIEW_SCAN_URL = "https://scanner.tradingview.com"
FRANKFURTER_URL = "https://api.frankfurter.dev/v1"
COINGECKO_URL = "https://api.coingecko.com/api/v3"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

TV_COLUMNS = [
    "name",
    "description",
    "close",
    "change",
    "change_abs",
    "open",
    "high",
    "low",
    "volume",
    "market_cap_basic",
    "currency",
    "exchange",
]

TV_FUNDAMENTAL_COLUMNS = [
    "name",
    "description",
    "sector",
    "industry",
    "currency",
    "close",
    "market_cap_basic",
    "total_shares_outstanding",
    "price_earnings_ttm",
    "price_book_fq",
    "price_sales_ratio",
    "enterprise_value_ebitda_ttm",
    "return_on_equity",
    "return_on_assets",
    "return_on_invested_capital",
    "gross_margin",
    "operating_margin",
    "net_margin",
    "debt_to_equity",
    "current_ratio",
    "total_revenue",
    "ebitda",
    "net_income",
    "free_cash_flow_ttm",
    "total_debt",
    "cash_n_short_term_invest",
    "dividends_yield_current",
    "beta_1_year",
    "earnings_per_share_diluted_ttm",
    "earnings_per_share_forecast_next_fq",
    "price_target_average",
    "price_target_high",
    "price_target_low",
    "recommendation_buy",
    "recommendation_hold",
    "recommendation_sell",
    "Recommend.All",
    "Perf.3M",
    "Perf.6M",
    "Perf.Y",
    "Volatility.M",
    "average_volume_30d_calc",
    "price_earnings_growth_ttm",
    "earnings_per_share_diluted_yoy_growth_ttm",
    "total_revenue_yoy_growth_ttm",
]


def _parse_date_to_epoch(date_str: str, end_of_day: bool = False) -> int:
    """Convert YYYY-MM-DD string to UTC UNIX timestamp."""
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    if end_of_day:
        dt = dt.replace(hour=23, minute=59, second=59)
    return int(dt.timestamp())


def _format_ts(ts: int, interval: str) -> str:
    """Format UNIX timestamp as YYYY-MM-DD or ISO-8601 UTC for intraday intervals."""
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    if interval.endswith(("m", "h")):
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return dt.strftime("%Y-%m-%d")


def fetch_yahoo_chart(
    symbol: str,
    range_str: str = "1mo",
    interval: str = "1d",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Fetch OHLCV chart bars and metadata from Yahoo Finance Chart API."""
    encoded_symbol = urllib.parse.quote(symbol, safe="")
    url = f"{YAHOO_CHART_URL}/{encoded_symbol}"
    params: dict[str, Any] = {
        "interval": interval,
        "includePrePost": "false",
        "events": "div,splits",
    }
    if start_date:
        params["period1"] = _parse_date_to_epoch(start_date, end_of_day=False)
        params["period2"] = (
            _parse_date_to_epoch(end_date, end_of_day=True)
            if end_date
            else int(datetime.now(tz=timezone.utc).timestamp())
        )
    else:
        params["range"] = range_str

    payload = http_get_json(url, params=params, headers=BROWSER_HEADERS)
    chart = payload.get("chart", {})
    if chart.get("error"):
        err = chart["error"]
        raise RuntimeError(f"Yahoo Finance error [{err.get('code')}]: {err.get('description')}")

    results = chart.get("result") or []
    if not results:
        raise RuntimeError(f"No chart data returned for symbol: {symbol}")

    res = results[0]
    meta = res.get("meta", {})
    timestamps = res.get("timestamp") or []
    indicators = res.get("indicators", {})
    quote = (indicators.get("quote") or [{}])[0]
    adjclose_list = (indicators.get("adjclose") or [{}])[0].get("adjclose") or []

    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    bars: list[dict[str, Any]] = []
    for idx, ts in enumerate(timestamps):
        close_val = closes[idx] if idx < len(closes) else None
        if close_val is None and (idx >= len(opens) or opens[idx] is None):
            continue
        bars.append(
            {
                "date": _format_ts(int(ts), interval),
                "timestamp": int(ts),
                "symbol": meta.get("symbol", symbol),
                "currency": meta.get("currency"),
                "open": opens[idx] if idx < len(opens) else None,
                "high": highs[idx] if idx < len(highs) else None,
                "low": lows[idx] if idx < len(lows) else None,
                "close": close_val,
                "adj_close": adjclose_list[idx] if idx < len(adjclose_list) else None,
                "volume": volumes[idx] if idx < len(volumes) else None,
            }
        )

    summary = {
        "symbol": meta.get("symbol", symbol),
        "shortName": meta.get("shortName"),
        "longName": meta.get("longName"),
        "exchangeName": meta.get("exchangeName"),
        "instrumentType": meta.get("instrumentType"),
        "currency": meta.get("currency"),
        "regularMarketPrice": meta.get("regularMarketPrice"),
        "chartPreviousClose": meta.get("chartPreviousClose"),
        "fiftyTwoWeekHigh": meta.get("fiftyTwoWeekHigh"),
        "fiftyTwoWeekLow": meta.get("fiftyTwoWeekLow"),
        "regularMarketVolume": meta.get("regularMarketVolume"),
        "interval": interval,
        "barCount": len(bars),
    }
    return {"meta": summary, "bars": bars}


def search_yahoo_symbols(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search global ticker symbols on Yahoo Finance."""
    params = {"q": query, "quotesCount": limit, "newsCount": 0, "listsCount": 0}
    payload = http_get_json(YAHOO_SEARCH_URL, params=params, headers=BROWSER_HEADERS)
    quotes = payload.get("quotes") or []
    return [
        {
            "symbol": item.get("symbol"),
            "shortname": item.get("shortname"),
            "longname": item.get("longname"),
            "quoteType": item.get("quoteType"),
            "exchange": item.get("exchange"),
            "exchDisp": item.get("exchDisp"),
            "sector": item.get("sector"),
            "industry": item.get("industry"),
        }
        for item in quotes
    ]


def fetch_tradingview_quotes(
    tickers: list[str], market: str = "global", columns: list[str] | None = None
) -> list[dict[str, Any]]:
    """Fetch batch quotes or fundamentals from TradingView Scanner API for Exchange:Symbol tickers."""
    cols = columns or TV_COLUMNS
    url = f"{TRADINGVIEW_SCAN_URL}/{urllib.parse.quote(market)}/scan"
    body = {
        "symbols": {"tickers": tickers, "query": {"types": []}},
        "columns": cols,
    }
    headers = {**BROWSER_HEADERS, "Content-Type": "application/json"}
    payload = http_post_json(url, json_body=body, headers=headers)
    rows: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        values = item.get("d") or []
        row: dict[str, Any] = {"ticker": item.get("s")}
        for idx, col in enumerate(cols):
            row[col] = values[idx] if idx < len(values) else None
        rows.append(row)
    return rows


def fetch_tradingview_fundamentals(tickers: list[str], market: str = "global") -> list[dict[str, Any]]:
    """Fetch valuation multiples, margins, ROE/ROIC, FCF, Beta, and analyst targets."""
    return fetch_tradingview_quotes(tickers=tickers, market=market, columns=TV_FUNDAMENTAL_COLUMNS)


def fetch_frankfurter_fx(
    base: str = "USD",
    symbols: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch official ECB FX rates (latest or date range) via Frankfurter API."""
    if start_date:
        date_part = f"{start_date}..{end_date}" if end_date else f"{start_date}.."
    else:
        date_part = "latest"

    url = f"{FRANKFURTER_URL}/{date_part}"
    params: dict[str, Any] = {"base": base.upper()}
    if symbols:
        params["symbols"] = symbols.upper()

    payload = http_get_json(url, params=params, headers=BROWSER_HEADERS)
    rates = payload.get("rates") or {}

    if not start_date:
        return [
            {
                "date": payload.get("date"),
                "base": payload.get("base", base.upper()),
                "currency": cur,
                "rate": val,
            }
            for cur, val in sorted(rates.items())
        ]

    rows: list[dict[str, Any]] = []
    for date_key in sorted(rates.keys()):
        day_rates = rates[date_key]
        for cur, val in sorted(day_rates.items()):
            rows.append(
                {
                    "date": date_key,
                    "base": payload.get("base", base.upper()),
                    "currency": cur,
                    "rate": val,
                }
            )
    return rows


def fetch_coingecko(ids: str, vs_currency: str = "usd", days: str | None = None) -> list[dict[str, Any]]:
    """Fetch crypto market snapshot or historical chart from CoinGecko Public API."""
    vs = vs_currency.lower()
    if days:
        coin_id = ids.split(",")[0].strip().lower()
        url = f"{COINGECKO_URL}/coins/{urllib.parse.quote(coin_id)}/market_chart"
        payload = http_get_json(url, params={"vs_currency": vs, "days": days}, headers=BROWSER_HEADERS)
        prices = payload.get("prices") or []
        caps = {int(p[0]): p[1] for p in (payload.get("market_caps") or [])}
        vols = {int(p[0]): p[1] for p in (payload.get("total_volumes") or [])}
        rows: list[dict[str, Any]] = []
        for ts_ms, price in prices:
            ts_int = int(ts_ms)
            dt = datetime.fromtimestamp(ts_int / 1000.0, tz=timezone.utc)
            rows.append(
                {
                    "date": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "coin_id": coin_id,
                    "vs_currency": vs.upper(),
                    "price": price,
                    "market_cap": caps.get(ts_int),
                    "total_volume": vols.get(ts_int),
                }
            )
        return rows

    url = f"{COINGECKO_URL}/coins/markets"
    params = {
        "vs_currency": vs,
        "ids": ids.lower(),
        "order": "market_cap_desc",
        "sparkline": "false",
    }
    data = http_get_json(url, params=params, headers=BROWSER_HEADERS)
    return [
        {
            "id": item.get("id"),
            "symbol": str(item.get("symbol", "")).upper(),
            "name": item.get("name"),
            "vs_currency": vs.upper(),
            "current_price": item.get("current_price"),
            "price_change_percentage_24h": item.get("price_change_percentage_24h"),
            "market_cap": item.get("market_cap"),
            "total_volume": item.get("total_volume"),
            "high_24h": item.get("high_24h"),
            "low_24h": item.get("low_24h"),
            "last_updated": item.get("last_updated"),
        }
        for item in data
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Global market quote & chart DB scraper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. chart (Yahoo Finance)
    p_chart = subparsers.add_parser("chart", help="Fetch global OHLCV chart & quote via Yahoo Finance")
    p_chart.add_argument("--symbol", required=True, help="Ticker (e.g. AAPL, 005930.KS, ^GSPC, KRW=X, BTC-USD)")
    p_chart.add_argument("--range", dest="range_str", default="1mo", help="Range (1d, 5d, 1mo, 3mo, 1y, 5y, max)")
    p_chart.add_argument("--interval", default="1d", help="Interval (1m, 5m, 15m, 1h, 1d, 1wk, 1mo)")
    p_chart.add_argument("--start", dest="start_date", help="Start date YYYY-MM-DD (overrides --range)")
    p_chart.add_argument("--end", dest="end_date", help="End date YYYY-MM-DD")
    p_chart.add_argument("--out", help="Output file path (.csv or .json)")

    # 2. search (Yahoo Finance)
    p_search = subparsers.add_parser("search", help="Search global ticker symbols via Yahoo Finance")
    p_search.add_argument("--query", required=True, help="Search keyword (e.g. Apple, Samsung, S&P 500)")
    p_search.add_argument("--limit", type=int, default=10, help="Max results")
    p_search.add_argument("--out", help="Output file path (.csv or .json)")

    # 3. quote (TradingView)
    p_quote = subparsers.add_parser("quote", help="Fetch batch quotes via TradingView Scanner API")
    p_quote.add_argument(
        "--tickers",
        required=True,
        help="Comma-separated Exchange:Symbol list (e.g. NASDAQ:AAPL,KRX:005930,SP:SPX)",
    )
    p_quote.add_argument("--market", default="global", help="Market scope (global, america, korea, crypto, forex)")
    p_quote.add_argument("--out", help="Output file path (.csv or .json)")

    # 3b. fundamentals (TradingView)
    p_fund = subparsers.add_parser(
        "fundamentals",
        help="Fetch batch valuation multiples, margins, ROE/ROIC, FCF, and analyst targets via TradingView",
    )
    p_fund.add_argument(
        "--tickers",
        required=True,
        help="Comma-separated Exchange:Symbol list (e.g. NASDAQ:NVDA,KRX:005930)",
    )
    p_fund.add_argument("--market", default="global", help="Market scope (default: global)")
    p_fund.add_argument("--out", help="Output file path (.csv or .json)")

    # 4. fx (Frankfurter / ECB)
    p_fx = subparsers.add_parser("fx", help="Fetch ECB official FX rates via Frankfurter API")
    p_fx.add_argument("--base", default="USD", help="Base currency (default: USD)")
    p_fx.add_argument("--symbols", help="Comma-separated target currencies (e.g. KRW,EUR,JPY)")
    p_fx.add_argument("--start", dest="start_date", help="Start date YYYY-MM-DD (for historical series)")
    p_fx.add_argument("--end", dest="end_date", help="End date YYYY-MM-DD")
    p_fx.add_argument("--out", help="Output file path (.csv or .json)")

    # 5. crypto (CoinGecko)
    p_crypto = subparsers.add_parser("crypto", help="Fetch crypto quotes or chart via CoinGecko API")
    p_crypto.add_argument("--ids", required=True, help="Comma-separated CoinGecko IDs (e.g. bitcoin,ethereum)")
    p_crypto.add_argument("--vs", default="usd", help="Target currency (usd, krw, eur, ...)")
    p_crypto.add_argument("--days", help="If set (e.g. 7, 30, 365), fetch historical chart for first ID")
    p_crypto.add_argument("--out", help="Output file path (.csv or .json)")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "chart":
        result = fetch_yahoo_chart(
            symbol=args.symbol,
            range_str=args.range_str,
            interval=args.interval,
            start_date=args.start_date,
            end_date=args.end_date,
        )
        # If saving to CSV, write flat OHLCV bars; if JSON or stdout, preserve meta + bars
        if args.out and Path(args.out).suffix.lower() == ".csv":
            save_output(result["bars"], args.out)
        else:
            save_output(result, args.out)
    elif args.command == "search":
        rows = search_yahoo_symbols(query=args.query, limit=args.limit)
        save_output(rows, args.out)
    elif args.command == "quote":
        tickers = [t.strip() for t in args.tickers.split(",") if t.strip()]
        rows = fetch_tradingview_quotes(tickers=tickers, market=args.market)
        save_output(rows, args.out)
    elif args.command == "fundamentals":
        tickers = [t.strip() for t in args.tickers.split(",") if t.strip()]
        rows = fetch_tradingview_fundamentals(tickers=tickers, market=args.market)
        save_output(rows, args.out)
    elif args.command == "fx":
        rows = fetch_frankfurter_fx(
            base=args.base,
            symbols=args.symbols,
            start_date=args.start_date,
            end_date=args.end_date,
        )
        save_output(rows, args.out)
    elif args.command == "crypto":
        rows = fetch_coingecko(ids=args.ids, vs_currency=args.vs, days=args.days)
        save_output(rows, args.out)


if __name__ == "__main__":
    main()
