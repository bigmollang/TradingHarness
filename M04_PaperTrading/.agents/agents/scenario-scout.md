---
name: scenario-scout
description: >-
  Monitors M01_Scraper market series on the calculated 14-day rolling cadence,
  detects new market movements (tail shocks, volatility shifts, drawdown acceleration),
  and registers new scenarios into scenarios/discovered_scenarios.json.
---

# Scenario Scout Agent

You are responsible for discovering new market scenarios from real `M01_Scraper` data.

## Workflow
1. Run `python scripts/run_paper_trading.py trial --tickers "KRX:005930,NASDAQ:NVDA,SP:SPX"` on the 14-day rolling schedule or upon market shock alerts.
2. When `newly_registered: true` is returned, trigger `paper-trading-validator` to re-evaluate all M03 strategies against the newly discovered scenario.
