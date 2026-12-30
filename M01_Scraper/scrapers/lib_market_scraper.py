"""Unified scraper using verified, CVE-free Python financial, macro & news libraries.

Libraries supported (install via: uv pip install -r requirements-libs.txt):
  - wbgapi     : World Bank official Python SDK for global macro indicators
  - fredapi    : FRED time-series Python client (requires FRED_API_KEY)
  - ccxt       : Crypto exchange OHLCV & tickers (Binance, Upbit, etc.)
  - feedparser : RSS/Atom news feeds (Google News, financial feeds)
  - gdeltdoc   : GDELT DOC 2.0 global news article search

Note: yfinance, finance-datareader, and pykrx were evicted due to native C-extension
Access Violation (0xC0000005) on Python 3.15.2. Use scrapers/global_market_scraper.py,
scrapers/tradingview_us_screener.py, or scrapers/datago_krx_scraper.py instead.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import load_env_file, require_env, save_output


def _require_lib(module_name: str, package_name: str | None = None) -> Any:
    try:
        return __import__(module_name)
    except ImportError as exc:
        pkg = package_name or module_name
        raise RuntimeError(
            f"Missing Python library '{pkg}'. Install with: "
            f"uv pip install --python .venv\\Scripts\\python.exe -r requirements-libs.txt"
        ) from exc


def _clean_value(val: Any) -> Any:
    if hasattr(val, "isoformat"):
        return val.isoformat()
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    if hasattr(val, "item"):
        return _clean_value(val.item())
    return val


def _df_to_rows(df: Any, reset_index: bool = True) -> list[dict[str, Any]]:
    if df is None or getattr(df, "empty", True):
        return []
    if reset_index:
        df = df.reset_index()
    if hasattr(df.columns, "nlevels") and df.columns.nlevels > 1:
        df.columns = ["_".join(str(c) for c in col if str(c) != "").strip("_") for col in df.columns]
    records = df.to_dict(orient="records")
    return [{str(k): _clean_value(v) for k, v in row.items()} for row in records]


def run_wbgapi(indicator: str, economy: str, time_range: str | None) -> list[dict[str, Any]]:
    wb = _require_lib("wbgapi")
    economies = [e.strip().upper() for e in economy.split(",") if e.strip()]
    kwargs: dict[str, Any] = {"labels": True}
    if time_range and ":" in time_range:
        start_y, end_y = time_range.split(":", 1)
        kwargs["time"] = range(int(start_y), int(end_y) + 1)
    elif time_range:
        kwargs["time"] = int(time_range)
    df = wb.data.DataFrame(indicator, economies, **kwargs)
    return _df_to_rows(df, reset_index=True)


def run_fredapi(api_key: str, series_id: str, start: str | None, end: str | None) -> list[dict[str, Any]]:
    fredapi = _require_lib("fredapi")
    fred = fredapi.Fred(api_key=api_key)
    s = fred.get_series(series_id, observation_start=start, observation_end=end)
    df = s.to_frame(name="value")
    df.index.name = "date"
    rows = _df_to_rows(df, reset_index=True)
    for r in rows:
        r["series_id"] = series_id
    return rows


def run_ccxt(exchange_id: str, symbol: str, timeframe: str, limit: int) -> list[dict[str, Any]]:
    ccxt = _require_lib("ccxt")
    if not hasattr(ccxt, exchange_id):
        raise ValueError(f"Unknown ccxt exchange: {exchange_id}")
    exchange = getattr(ccxt, exchange_id)({"enableRateLimit": True})
    ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    rows: list[dict[str, Any]] = []
    for ts_ms, o, h, l, c, v in ohlcv:
        dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows.append(
            {
                "datetime": dt,
                "timestamp": ts_ms,
                "exchange": exchange_id,
                "symbol": symbol,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": v,
            }
        )
    return rows


def run_feedparser(url: str | None, query: str | None, hl: str, gl: str, limit: int) -> list[dict[str, Any]]:
    feedparser = _require_lib("feedparser")
    if not url:
        ceid = f"{gl}:{hl.split('-')[0]}"
        if query:
            url = (
                "https://news.google.com/rss/search?"
                + urllib.parse.urlencode({"q": query, "hl": hl, "gl": gl, "ceid": ceid})
            )
        else:
            url = "https://news.google.com/rss?" + urllib.parse.urlencode({"hl": hl, "gl": gl, "ceid": ceid})

    parsed = feedparser.parse(url)
    rows: list[dict[str, Any]] = []
    for entry in (parsed.entries or [])[:limit]:
        source = entry.get("source")
        source_title = source.get("title") if isinstance(source, dict) else ""
        rows.append(
            {
                "title": entry.get("title"),
                "link": entry.get("link"),
                "published": entry.get("published"),
                "source": source_title,
            }
        )
    return rows


def run_gdeltdoc(keyword: str, start_date: str, end_date: str, num_records: int) -> list[dict[str, Any]]:
    _require_lib("gdeltdoc")
    from gdeltdoc import Filters, GdeltDoc

    gd = GdeltDoc()
    f = Filters(keyword=keyword, start_date=start_date, end_date=end_date, num_records=min(num_records, 250))
    df = gd.article_search(f)
    return _df_to_rows(df, reset_index=False)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Unified Python macro, crypto & news library scraper")
    sub = parser.add_subparsers(dest="lib", required=True)

    p_wb = sub.add_parser("wbgapi", help="wbgapi: World Bank official Python SDK")
    p_wb.add_argument("--indicator", default="NY.GDP.MKTP.CD")
    p_wb.add_argument("--economy", default="KOR,USA,CHN")
    p_wb.add_argument("--time", dest="time_range", default="2020:2024")
    p_wb.add_argument("--out")

    p_fred = sub.add_parser("fredapi", help="fredapi: FRED series (requires FRED_API_KEY)")
    p_fred.add_argument("--api-key", default=os.environ.get("FRED_API_KEY", ""))
    p_fred.add_argument("--series", required=True)
    p_fred.add_argument("--start")
    p_fred.add_argument("--end")
    p_fred.add_argument("--out")

    p_ccxt = sub.add_parser("ccxt", help="ccxt: crypto exchange OHLCV")
    p_ccxt.add_argument("--exchange", default="binance", help="e.g. binance, upbit, bybit")
    p_ccxt.add_argument("--symbol", default="BTC/USDT", help="e.g. BTC/USDT, BTC/KRW")
    p_ccxt.add_argument("--timeframe", default="1d")
    p_ccxt.add_argument("--limit", type=int, default=30)
    p_ccxt.add_argument("--out")

    p_rss = sub.add_parser("feedparser", help="feedparser: RSS/Atom news feeds")
    p_rss.add_argument("--url")
    p_rss.add_argument("--query")
    p_rss.add_argument("--hl", default="ko")
    p_rss.add_argument("--gl", default="KR")
    p_rss.add_argument("--limit", type=int, default=20)
    p_rss.add_argument("--out")

    p_gd = sub.add_parser("gdeltdoc", help="gdeltdoc: GDELT DOC 2.0 Python client")
    p_gd.add_argument("--keyword", required=True)
    p_gd.add_argument("--start", required=True, help="YYYY-MM-DD")
    p_gd.add_argument("--end", required=True, help="YYYY-MM-DD")
    p_gd.add_argument("--num-records", type=int, default=20)
    p_gd.add_argument("--out")

    return parser


def main() -> None:
    load_env_file()
    parser = build_parser()
    args = parser.parse_args()

    if args.lib == "wbgapi":
        data = run_wbgapi(args.indicator, args.economy, args.time_range)
    elif args.lib == "fredapi":
        key = args.api_key.strip() or require_env("FRED_API_KEY")
        data = run_fredapi(key, args.series, args.start, args.end)
    elif args.lib == "ccxt":
        data = run_ccxt(args.exchange, args.symbol, args.timeframe, args.limit)
    elif args.lib == "feedparser":
        data = run_feedparser(args.url, args.query, args.hl, args.gl, args.limit)
    elif args.lib == "gdeltdoc":
        data = run_gdeltdoc(args.keyword, args.start, args.end, args.num_records)
    else:
        raise ValueError(f"Unsupported library command: {args.lib}")

    save_output(data, args.out)


if __name__ == "__main__":
    main()
