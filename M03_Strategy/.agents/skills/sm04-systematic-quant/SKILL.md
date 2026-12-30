---
name: sm04-systematic-quant
description: >-
  Execute SM04 Systematic Quant strategies (daily/weekly/monthly bars): S2M01
  Trend & Dual Momentum (20/60/120/200 SMA alignment, N-day breakout, absolute
  momentum vs cash/T-bill, relative momentum, ATR), S2M02 Cross-Sectional Multi-Factor
  (Value + Quality + Momentum + Low-Vol composite z-score top-N selection), and S2M03
  Mean Reversion Swing (price > 200 SMA, RSI oversold, Bollinger %B < 0). Use when
  generating rule-based quant signals or ranking factor universes.
---

# SM04 | Systematic Quant (시스템 / 팩터 퀀트)

Implements [SM04_Systematic_Quant.md](../../../SM04_Systematic_Quant/SM04_Systematic_Quant.md)
and its three sub-strategies:

- **S2M01 (`S2M01_Trend_Dual_Momentum`)**: Checks moving-average alignment (`20 > 60 > 120 > 200`), N-day high breakout, absolute momentum (`12M return > risk_free_rate`), and relative momentum ranking.
- **S2M02 (`S2M02_Multi_Factor`)**: Computes cross-sectional z-scores across Value (`PER/PBR/EV_EBITDA`), Quality (`ROE/GPM/Low Debt`), Momentum (`6M/12M return`), and Low Volatility, selecting the top-N portfolio.
- **S2M03 (`S2M03_Mean_Reversion`)**: Identifies swing buy setups where `Price > 200 SMA` (uptrend filter) AND `RSI <= 30` or `Bollinger %B <= 0.05`.

## Execution

```bash
python .agents/skills/sm04-systematic-quant/scripts/run_sm04.py --demo
```

Run with live `M01_Scraper` (Yahoo OHLCV + Mid/Small-Cap Screener or TradingView Fundamentals) data:

```bash
python .agents/skills/sm04-systematic-quant/scripts/run_sm04.py --source m01-m02 --cap-tier mid-small --market korea
python .agents/skills/sm04-systematic-quant/scripts/run_sm04.py --source m01-m02 --symbols SPY,QQQ,EFA --tickers NASDAQ:AAPL,NASDAQ:NVDA,KRX:005930
```

Run a specific sub-strategy:

```bash
python .agents/skills/sm04-systematic-quant/scripts/run_sm04.py --strategy s2m02 --top-n 3 --output json
```

## Verification

Verify generated signals (`ENTER_LONG`, `DEFENSIVE_CASH`, `STAGED_BUY`, `HOLD`) and backtest metrics (`CAGR`, `MDD`, `Sharpe`).
