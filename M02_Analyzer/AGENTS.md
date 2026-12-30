# M02_Analyzer Project Architecture & Data Rule

## Core Data-Source Rule
- **All foundational data** (market quotes, fundamentals, financial statements, shareholders, disclosures, customs P×Q trade, macro indicators, and news) for every module in `M02_Analyzer` (`SM01`–`SM04`) **must be provided by `../M01_Scraper`**.
- **Never** implement standalone external HTTP/API scrapers directly inside `M02_Analyzer` modules. If `M01_Scraper` lacks a required data endpoint or field, **extend `M01_Scraper` first** (with security guards in `scrapers/common.py`) and import it from `M02_Analyzer`.

## Module Map
- `SM01_Geographic/`: World Map & Country→Company Hierarchy Workbench (`sm01_geo.py`, `server.py`, `desktop_app.py`, `SM01_Geographic.exe`) — uses `M01_Scraper` (`google_news_rss_scraper.py`, `worldbank_oecd_scraper.py`).
- `SM02_Quantitative_Analysis/`: Financial Statements, Multiples, DCF/S-RIM, DuPont & ROIC-WACC (`sm02_quant.py`) — uses `M01_Scraper` (`global_market_scraper.py fundamentals`, `opendart_scraper.py financials-full`).
- `SM03_Qualitative_Analysis/`: Porter's 5 Forces, Economic Moat, Value Chain, Governance (`sm03_qual.py`) — uses `M01_Scraper` (`global_market_scraper.py`, `opendart_scraper.py shareholders/disclosures`, `google_news_rss_scraper.py`).
- `SM04_Leading_Alternative_Analysis/`: Trade ASP ($P \times Q$), Backlog/Contracts, Consensus Revision (`sm04_leading.py`) — uses `M01_Scraper` (`customs_trade_scraper.py`, `opendart_scraper.py disclosures`, `global_market_scraper.py fundamentals`, `google_news_rss_scraper.py`).
