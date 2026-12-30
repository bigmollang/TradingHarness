---
name: sm04-leading-alternative-analysis
description: Track leading & alternative stock indicators (Korea Customs P×Q Trade & ASP, Open DART Supply-Contract Backlog, Analyst Target Price & EPS Revision Momentum) via M01_Scraper. Use before earnings releases to detect revenue visibility and consensus inflection points.
---

# SM04 Leading & Alternative Data Analysis Skill

Automates all 3 leading-indicator sub-modules in `SM04_Leading_Alternative_Analysis/` powered by `M01_Scraper`.

## Sub-Modules Covered
- **S2M01 Trade & ASP (`P×Q`) Tracking**: Korea Customs HS-code monthly export USD, weight(kg), and `ASP = USD/kg` MoM trends (`customs_trade_scraper.py`).
- **S2M02 Backlog & Utilization**: Open DART `단일판매·공급계약`/`수주`/`증설` disclosure scanner + recent contract news (`opendart_scraper.py` + `google_news_rss_scraper.py`).
- **S2M03 Consensus & Revision**: Analyst average/high/low target price upside %, Buy/Hold/Sell distribution, and Trailing vs Next-Quarter Forecast EPS momentum (`global_market_scraper.py fundamentals`).

## Quick Execution

```powershell
# Full leading indicators for a Korean semiconductor stock (Trade ASP + Backlog + Consensus)
python SM04_Leading_Alternative_Analysis/sm04_leading.py --ticker KRX:005930 --corp-code 00126380 --hs-code 854232 --country US --start 202601 --end 202612

# Consensus & order-news check for a US/global stock
python SM04_Leading_Alternative_Analysis/sm04_leading.py --ticker NASDAQ:NVDA --mode consensus
python SM04_Leading_Alternative_Analysis/sm04_leading.py --ticker NASDAQ:NVDA --mode backlog
```
