---
name: m04-paper-trading-env
description: >-
  Configure and run the point-in-time Paper Trading Environment (t+1 fill,
  dynamic ADTV slippage, fees/sell tax, 5% ADTV liquidity cap, and MDD circuit breaker).
  Use when simulating order execution or computing risk-adjusted portfolio metrics.
---

# M04 | Paper Trading Environment

Implements [Paper_Trading_Methodology.md](../../../docs/Paper_Trading_Methodology.md) via `scripts/m04_core/paper_env.py` and `scripts/m04_core/metrics.py`.

## Key Guarantees
- **No Look-Ahead Bias**: Signals generated at bar $t$ are queued and executed at bar $t+1$ open.
- **Realistic Cost Model**: Brokerage fee (1.5 bps), KR sell tax (18 bps), base slippage (10 bps) + ADTV market impact (50 bps $\times$ participation).
- **Risk & Liquidity Controls**: 5% ADTV cap per bar and -15% MDD circuit breaker scaling exposure to 25%.

## Usage
```bash
python scripts/run_paper_trading.py validate --source auto --output json
```
