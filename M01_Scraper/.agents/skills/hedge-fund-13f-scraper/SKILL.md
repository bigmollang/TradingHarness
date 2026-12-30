---
name: hedge-fund-13f-scraper
description: >-
  Scrape institutional hedge fund portfolios and Form 13F-HR holdings directly from the official
  SEC EDGAR database using zero-dependency Python (scrapers/sec_edgar_13f_scraper.py or m01-13f).
  Supports fund CIK search, 13F filing history, holdings XML parsing, and quarter-over-quarter
  position diffing. Use when asked for hedge fund 13F portfolios, institutional holdings, or SEC
  13F filings.
---

# Hedge Fund Form 13F Scraper (SEC EDGAR)

Collect institutional Form 13F-HR holdings directly from SEC EDGAR using `scrapers/sec_edgar_13f_scraper.py` (globally `m01-13f`).

## 1. Operating Rules

1. **SEC Fair Access Compliance:**
   - Never call SEC EDGAR without a valid `User-Agent` header (`Name Contact@domain` format; configured automatically by the script or via `SEC_EDGAR_USER_AGENT` in `.env`).
   - Respect the **10 req/sec** ceiling (`0.15s` delay enforced between requests).
2. **Data Interpretation Rules (from `Datasource.md`):**
   - **Lag:** 13F-HR filings reflect quarter-end holdings disclosed up to 45 days after quarter end.
   - **Long-only bias:** Covers US-listed long equities and certain options; excludes shorts, cash, and most non-US/private assets.
   - **Always check `shares` alongside `value`:** Use the `diff` subcommand to inspect share count changes (`NEW`, `INCREASED`, `DECREASED`, `SOLD_OUT`) rather than relying solely on market value.

## 2. Standard Commands

```powershell
# 1. Search fund CIK by name
python scrapers/sec_edgar_13f_scraper.py search --query "Berkshire Hathaway" --out output/13f_search.json

# 2. List recent 13F-HR filings for a CIK
python scrapers/sec_edgar_13f_scraper.py filings --cik 0001067983 --limit 5 --out output/brk_filings.json

# 3. Fetch latest 13F-HR holdings (aggregated by CUSIP)
python scrapers/sec_edgar_13f_scraper.py holdings --cik 0001067983 --out output/brk_13f_latest.csv

# 4. Compare latest two quarters (QoQ position changes)
python scrapers/sec_edgar_13f_scraper.py diff --cik 0001067983 --out output/brk_13f_qoq.csv
```

## 3. Validate Output

- Confirm exit code is `0` and output file is non-empty.
- On `HTTP 403`, verify `SEC_EDGAR_USER_AGENT` follows `AppName Contact@domain.com` format.
