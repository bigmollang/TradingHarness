---
name: macro-trade-news-scraper
description: >-
  Collect Korean and global macroeconomic indicators, international trade statistics, and news
  articles using zero-dependency Python scripts in scrapers/ backed by official API documentation
  (KOSIS, Korea Customs data.go.kr, UN Comtrade, FRED, World Bank, OECD, Naver News, Google News
  RSS, GDELT, NewsAPI, GNews, NewsData). Use when collecting macro/trade data or news articles.
---

# Macro, Trade & News API Scraper

Collect structured macroeconomic, trade, and news data using zero-dependency Python scripts in `scrapers/`.

## 1. Operating Rules

1. **Follow Official Docs Only:** Every script in this skill implements the exact endpoint, authentication, and parameter rules documented in [macro-trade-news-api-docs.md](./references/macro-trade-news-api-docs.md).
2. **Respect Excluded APIs:** Do not attempt to build scrapers for **K-STAT**, **BIGKinds**, or **Trading Economics** unless the user supplies institutional/paid credentials, as they lack free self-service public REST access.
3. **Keyless vs. Key-Required Execution:**
   - **Keyless (run immediately):** `un_comtrade_scraper.py`, `worldbank_oecd_scraper.py`, `google_news_rss_scraper.py`, `gdelt_news_scraper.py`.
   - **API-Key Required (check `.env` first):** `kosis_scraper.py` (`KOSIS_API_KEY`), `customs_trade_scraper.py` (`DATA_GO_KR_SERVICE_KEY`), `fred_scraper.py` (`FRED_API_KEY`), `naver_news_scraper.py` (`NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`), `global_news_api_scraper.py` (`NEWSAPI_KEY`, `GNEWS_API_KEY`, `NEWSDATA_API_KEY`).
4. **Always Persist Output:** Pass `--out output/<filename>.csv` or `.json` and verify exit code `0`.

## 2. Script Selection Table

| Category | API | Script | Auth Env Var |
| :--- | :--- | :--- | :--- |
| 국내 통계 | 통계청 KOSIS | `scrapers/kosis_scraper.py` | `KOSIS_API_KEY` |
| 국내 무역 | 관세청 수출입실적 | `scrapers/customs_trade_scraper.py` | `DATA_GO_KR_SERVICE_KEY` |
| 글로벌 무역 | UN Comtrade v1 | `scrapers/un_comtrade_scraper.py` | None (Preview) |
| 미국/글로벌 거시 | FRED API | `scrapers/fred_scraper.py` | `FRED_API_KEY` |
| 글로벌 거시 | World Bank / OECD | `scrapers/worldbank_oecd_scraper.py` | None |
| 국내 뉴스 | 네이버 검색 뉴스 | `scrapers/naver_news_scraper.py` | `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` |
| 국내/글로벌 뉴스 | 구글 뉴스 RSS | `scrapers/google_news_rss_scraper.py` | None |
| 글로벌 뉴스/이벤트 | GDELT DOC 2.0 | `scrapers/gdelt_news_scraper.py` | None |
| 글로벌 뉴스 (유료/부분무료) | NewsAPI / GNews / NewsData | `scrapers/global_news_api_scraper.py` | `NEWSAPI_KEY` / `GNEWS_API_KEY` / `NEWSDATA_API_KEY` |
