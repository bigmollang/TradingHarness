---
name: m04-market-regime-detector
description: >-
  Detect current market regime, identify new market movements (tail shocks,
  volatility shifts, drawdown acceleration, trend breakouts) from M01 data,
  register new scenarios, and manage the 14-day / 90-day periodic trial cadence.
---

# M04 | Market Regime Detector & Scenario Discovery

Implements [Market_Regime_Detection.md](../../../docs/Market_Regime_Detection.md) via `scripts/m04_core/regime_detector.py`.

## Periodic Trial Cadence
- **Rolling Anomaly Trial**: Every **14 calendar days** (~10 trading days)
- **Walk-Forward Recalibration**: Every **90 calendar days** (~63 trading days)
- **Event-Driven**: Immediate on M03 change or $\ge 2.5\sigma$ market anomaly

## Execution
```bash
python scripts/run_paper_trading.py trial --tickers "KRX:005930,NASDAQ:NVDA,SP:SPX"
```
