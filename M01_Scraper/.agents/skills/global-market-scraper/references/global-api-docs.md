# Global Market Quote, Chart, FX & Crypto Reference

Reference for global market data endpoints used by `scrapers/global_market_scraper.py` and `scrapers/tradingview_us_screener.py`.
Endpoints are strictly separated into **Officially Documented Public APIs** and **Undocumented Web-App JSON Endpoints**.

---

## Part A. Officially Documented Public APIs (No API Key Required)

### 1. Frankfurter (European Central Bank FX Rates)
- **Official Docs:** https://frankfurter.dev/docs
- **Base URL:** `https://api.frankfurter.dev/v1` *(Note: `v1` is frozen/legacy; newer integrations may also target `v2`)*
- **Auth:** None required.
- **Update Cadence:** Updated daily on working days around 16:00 CET.
- **Rate Limit:** No hard daily/monthly quota on the public API; automated abuse protection applies (cache repeated lookups locally).
- **Key Endpoints:**
  - `GET /v1/latest` — Latest working-day FX rates (`base` default `EUR`, `symbols` comma-separated).
  - `GET /v1/{YYYY-MM-DD}` — Historical rates for a specific UTC date.
  - `GET /v1/{start}..{end}` (or `/v1/{start}..`) — Time series over a date range (`base`, `symbols`).
  - `GET /v1/currencies` — Supported currency codes and names.

---

### 2. CoinGecko Public API (Cryptocurrency)
- **Official Docs:** https://docs.coingecko.com/
- **Base URL:** `https://api.coingecko.com/api/v3`
- **Auth:** None required for Public/Demo keyless tier.
- **Cache / Update Cadence:** Every 60 seconds on Public/Demo tier.
- **Rate Limit:** Public/Demo tier is typically ~100 calls/min (keyless IP-based limits can fluctuate dynamically with global traffic). Exceeding the limit returns **HTTP 429 (Too Many Requests)**, and error responses count toward quotas.
- **Key Endpoints:**
  - `GET /coins/markets` — Market snapshot (`vs_currency` required; optional `ids`, `category`, `order`, `per_page` max 250, `page`, `sparkline`, `price_change_percentage`).
  - `GET /coins/{id}/market_chart` — Historical rolling chart (`vs_currency` required, `days` required: `1`, `7`, `14`, `30`, `90`, `180`, `365`, or `max`; Demo/Public historical window is capped at 365 days; optional `interval`: `hourly` or `daily`).
  - `GET /coins/{id}/market_chart/range` — Custom date range using `from` and `to` UNIX timestamps.

---

## Part B. Undocumented Web-App JSON Endpoints (Unofficial)

> **Policy Note:** The endpoints below do **not** have official public REST developer documentation. They are web-app JSON backends verified via HTTP inspection and may change schemas or enforce stricter bot/rate limits without notice. Always send a standard browser `User-Agent` header and avoid high-frequency polling.

### 3. Yahoo Finance Chart & Search JSON
- **Official REST Docs:** None (unofficial web-app backend).
- **Endpoints:**
  - `GET https://query1.finance.yahoo.com/v8/finance/chart/{symbol}`
    - Params: `interval` (`1m`, `5m`, `15m`, `1h`, `1d`, `1wk`, `1mo`), `range` (`1d`, `5d`, `1mo`, `3mo`, `6mo`, `1y`, `5y`, `max`) OR `period1` & `period2` (UNIX epoch seconds), `includePrePost`, `events` (`div,splits`).
    - Symbols: US (`AAPL`), KRX (`005930.KS`), Indices (`^GSPC`, `^IXIC`, `^KS11`), FX (`KRW=X`), Commodities (`GC=F`), Crypto (`BTC-USD`).
  - `GET https://query2.finance.yahoo.com/v1/finance/search`
    - Params: `q` (search keyword), `quotesCount`, `newsCount`, `listsCount`.
- **Operational Caveats:** Missing or bot-like `User-Agent` headers may trigger HTTP 403/429.

---

### 4. TradingView Scanner JSON
- **Official REST Docs:** None (TradingView official docs cover Charting Library / Widgets, not the internal scanner backend).
- **Endpoint:** `POST https://scanner.tradingview.com/{market}/scan`
  - `{market}`: `america`, `global`, `korea`, `crypto`, `forex`
- **Request Body (JSON):**
  - `symbols`: `{"tickers": ["NASDAQ:AAPL", "KRX:005930"], "query": {"types": []}}` (for batch lookup)
  - `filter`: Array of `{left, operation, right}` (e.g., `exchange` `in_range` `["NASDAQ", "NYSE", "AMEX"]`, `type` `in_range` `["stock", "dr"]`, `close` `greater` `1.0`)
  - `columns`: e.g., `name`, `description`, `exchange`, `close`, `change`, `volume`, `premarket_close`, `premarket_change`, `premarket_volume`, `postmarket_close`, `postmarket_change`, `postmarket_volume`, `market_cap_basic`, `sector`
  - `sort`: `{"sortBy": "<column>", "sortOrder": "desc" | "asc"}`
  - `range`: `[start_index, end_index]`

---

## Part C. Blocked / Excluded HTML Targets

Do **not** attempt direct HTTP HTML scraping against the following sites without an explicit browser/alternative plan:
- **Investing.com** — `HTTP 403 Forbidden` (Cloudflare protection)
- **Google Finance** — JS/bot verification challenge (`Verifying...`)
- **Nasdaq API** — Connection/read timeout (Akamai bot protection)
- **Stooq CSV** — Returns HTML challenge page instead of CSV
