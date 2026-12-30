---
name: global-market-scraper
description: >-
  Collect global equities, ETFs, indices, FX rates, crypto prices, OHLCV charts, and US market
  movers/screeners using zero-dependency Python scripts in scrapers/. Combines officially
  documented public APIs (Frankfurter ECB, CoinGecko) with verified JSON endpoints (Yahoo Finance,
  TradingView Scanner) as alternatives to bot-blocked HTML sites. Use when asked for global
  market quotes, historical charts, FX/crypto rates, or US top gainers/screeners.
---

# Global Market Quote, Chart & Screener Scraper

Collect structured global market data using zero-dependency Python scripts (`scrapers/global_market_scraper.py` and `scrapers/tradingview_us_screener.py`).

## 1. Select the Right Tool & Source

Consult [global-api-docs.md](./references/global-api-docs.md) for exact endpoints, official doc links, rate limits, and caveats:

| Need | Source | Official Docs? | Script / Command |
| :--- | :--- | :--- | :--- |
| Global OHLCV charts & quotes | Yahoo Finance Chart JSON | No (unofficial) | `global_market_scraper.py chart` |
| Global ticker symbol lookup | Yahoo Finance Search JSON | No (unofficial) | `global_market_scraper.py search` |
| Multi-market batch quotes | TradingView Global Scanner | No (unofficial) | `global_market_scraper.py quote` |
| US market movers / screener | TradingView US Scanner | No (unofficial) | `tradingview_us_screener.py` |
| Official ECB FX rates & series | Frankfurter API v1 | Yes (`frankfurter.dev/docs`) | `global_market_scraper.py fx` |
| Crypto prices & historical charts | CoinGecko Public API | Yes (`docs.coingecko.com`) | `global_market_scraper.py crypto` |

## 2. Operating Rules

1. **Do Not Scrape Blocked HTML Sites Directly:** Investing.com (`403`), Google Finance (JS challenge), Nasdaq API (timeout), and Stooq (HTML challenge) block direct `urllib` requests. Always use the JSON endpoints above instead.
2. **Respect Official vs. Unofficial Boundaries:**
   - If the user requires **strictly officially documented APIs only**, use `fx` (Frankfurter) and `crypto` (CoinGecko) from `global_market_scraper.py`, or domestic/official brokerage APIs via `korean-stock-api-scraper`.
   - Clearly label Yahoo Finance and TradingView results as sourced from undocumented web-app JSON endpoints when accuracy/provenance matters.
3. **US Market Session Rule (`tradingview_us_screener.py`):**
   - Check the current US Eastern Time (`09:30–16:00 EST/EDT` regular session).
   - Before regular market open, run `--session premarket` (and optionally `--session regular` for the prior close).
   - After regular market close, use `--session postmarket` for extended-hours movers or `--session regular` for the day's regular session.
   - Always keep liquidity/price filters active (`--min-price 1.0` and `--min-volume`) to exclude illiquid OTC/penny-stock noise unless the user explicitly asks for them.
4. **Rate-Limit Discipline:**
   - CoinGecko Public tier allows ~100 calls/min and caps rolling `market_chart` history at `365` days (`HTTP 429` on excess).
   - Frankfurter updates daily around `16:00 CET`; avoid redundant repeated calls for static historical ranges.
   - Always pass browser-like `User-Agent` headers (handled automatically by the scripts).

## 3. Standard Commands

Always pass `--out <path>.csv` or `--out <path>.json` to persist results cleanly:

```powershell
# Global OHLCV chart (Yahoo Finance)
python scrapers/global_market_scraper.py chart --symbol AAPL --range 1mo --interval 1d --out output/global_aapl_chart.csv

# Global ticker search (Yahoo Finance)
python scrapers/global_market_scraper.py search --query Samsung --limit 5 --out output/global_search_samsung.json

# Multi-market batch quotes (TradingView Global Scanner)
python scrapers/global_market_scraper.py quote --tickers "NASDAQ:AAPL,KRX:005930,SP:SPX,FX_IDC:USDKRW" --out output/global_quotes.csv

# US Market Screener / Top Gainers (TradingView US Scanner)
python scrapers/tradingview_us_screener.py --session premarket --limit 5 --out output/us_premarket_top5.csv
python scrapers/tradingview_us_screener.py --session regular --limit 20 --min-market-cap 1000000000 --out output/us_regular_top20.csv

# Official ECB FX rates (Frankfurter)
python scrapers/global_market_scraper.py fx --base USD --symbols KRW,EUR,JPY --start 2026-12-01 --end 2026-12-18 --out output/global_fx.csv

# Crypto snapshot / chart (CoinGecko)
python scrapers/global_market_scraper.py crypto --ids bitcoin,ethereum --vs usd --out output/global_crypto.csv
```

## 4. Validate Output

- Confirm exit code is `0` and the generated `.csv` or `.json` file under `output/` is non-empty.
- On `HTTP 429` (rate limit) or `HTTP 403`, pause and reduce request frequency; do not loop retries aggressively.
