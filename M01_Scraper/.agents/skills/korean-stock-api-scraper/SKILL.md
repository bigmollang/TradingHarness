---
name: korean-stock-api-scraper
description: >-
  Scrape Korean stock market, corporate disclosure, financial statement, and macroeconomic data
  using free official developer APIs (Open DART, Bank of Korea ECOS, data.go.kr KRX, KIS Developers,
  Kiwoom REST, Toss Invest, NH PLUG, and KB Securities). Use when the user asks to collect, query,
  or export Korean stock prices, filings, financials, or macro indicators from official APIs.
---

# Korean Stock & Macro Official API Scraper

Collect structured market, disclosure, financial, and macroeconomic data using the zero-dependency Python scripts in `scrapers/` backed by official developer documentation.

## 1. Select the Right Official API

Choose the API based on data type and credential availability (see [official-api-docs.md](./references/official-api-docs.md) for full endpoints, parameters, rate limits, and error codes):

| Need | API | Script | Auth Required |
| :--- | :--- | :--- | :--- |
| Macro rates, FX, CPI | Bank of Korea ECOS | [ecos_scraper.py](../../../../scrapers/ecos_scraper.py) | `ECOS_API_KEY` (defaults to `sample`) |
| Disclosures, financials, corp codes | FSS Open DART | [opendart_scraper.py](../../../../scrapers/opendart_scraper.py) | `OPENDART_API_KEY` |
| Daily KRX stock prices (EOD) | data.go.kr FSC Stock Info | [datago_krx_scraper.py](../../../../scrapers/datago_krx_scraper.py) | `DATA_GO_KR_SERVICE_KEY` |
| Real-time/daily quotes (KIS) | KIS Developers | [kis_scraper.py](../../../../scrapers/kis_scraper.py) | `KIS_APP_KEY`, `KIS_APP_SECRET` |
| Stock info & market list (Kiwoom) | Kiwoom REST API | [kiwoom_scraper.py](../../../../scrapers/kiwoom_scraper.py) | `KIWOOM_APP_KEY`, `KIWOOM_SECRET_KEY` |
| Quotes, orderbook, trades (Toss) | Toss Securities Open API | [toss_scraper.py](../../../../scrapers/toss_scraper.py) | `TOSS_CLIENT_ID`, `TOSS_CLIENT_SECRET` |
| Multi-asset quotes (NH) | NH Investment PLUG | [nhplug_scraper.py](../../../../scrapers/nhplug_scraper.py) | `NHPLUG_APP_KEY`, `NHPLUG_APP_SECRET` |
| Domestic quotes (KB) | KB Securities Open API | [kbsec_scraper.py](../../../../scrapers/kbsec_scraper.py) | `KBSEC_BASE_URL`, `KBSEC_APP_KEY`, `KBSEC_APP_SECRET` |

> **Scope Rule:** Only use official, free APIs. Do not substitute unofficial scrapers (`yfinance`, `FinanceDataReader`) or freemium APIs (`Alpha Vantage`, `Polygon.io`, `Twelve Data`) unless the user explicitly asks for them.

## 2. Check Credentials

1. Check if `.env` exists in the workspace root (`cp .env.example .env` if needed).
2. Verify that the target API's environment variable is set before running.
3. For quick verification without any API key, run `ecos_scraper.py` with its built-in `sample` key.

## 3. Run the Scraper

Always pass `--out <path>.csv` or `--out <path>.json` to persist results cleanly:

```powershell
# Macro series (Bank of Korea ECOS - works immediately with sample key)
python scrapers/ecos_scraper.py search --stat-code 721Y001 --cycle M --start-date 202501 --end-date 202512 --out output/ecos_rates.csv

# Open DART: find 8-digit corp_code, then fetch disclosures or financials
python scrapers/opendart_scraper.py corp-codes --query 삼성전자 --out output/corp_codes.json
python scrapers/opendart_scraper.py financials --corp-code 00126380 --year 2025 --report-code 11011 --out output/samsung_fin.csv

# data.go.kr KRX daily stock prices (updated D+1 after 13:00 KST)
python scrapers/datago_krx_scraper.py --code 005930 --date 20261218 --out output/samsung_krx.csv

# KIS Developers (use --paper for 모의투자)
python scrapers/kis_scraper.py --paper price --code 005930 --out output/kis_price.json
python scrapers/kis_scraper.py --paper daily --code 005930 --start-date 20261201 --end-date 20261218 --out output/kis_daily.csv

# Kiwoom REST API (use --mock for 모의투자)
python scrapers/kiwoom_scraper.py --mock stock-info --code 005930 --out output/kiwoom_info.json
```

## 4. Validate Output & Handle Errors

- Verify the exit code is `0` and the output file is non-empty.
- If an API returns an auth or rate-limit error, consult [official-api-docs.md](./references/official-api-docs.md) for the exact status code (`010`/`020` on Open DART, `INFO-100`/`INFO-200` on ECOS, `403` Allowed IP on Toss, token rate limits on KIS/Kiwoom).
- Brokerage OAuth tokens are automatically cached under `.cache/` to respect token issuance limits (e.g., KIS 1 request/min).
