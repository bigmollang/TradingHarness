---
name: sm05-volatility-income
description: >-
  Execute SM05 Volatility & Income strategies: S2M01 Covered Call / Dividend Income
  ETF evaluation (monthly distribution yield, total return, upside capture ratio)
  and S2M02 Volatility Targeting (scaling risk-asset vs cash weights inversely to
  20-day realized volatility to hit a 10-15% target volatility). Use when sizing
  income ETFs or dynamically adjusting portfolio risk-asset/cash exposure.
---

# SM05 | Volatility & Income (변동성 및 인컴 전략)

Implements [SM05_Volatility_Income.md](../../../SM05_Volatility_Income/SM05_Volatility_Income.md)
and its two sub-strategies:

- **S2M01 (`S2M01_Covered_Call_Income`)**: Evaluates covered-call and dividend ETFs (`JEPI`, `JEPQ`, domestic covered-call ETFs) on annualized/monthly distribution yield, total return (TR), and upside capture ratio.
- **S2M02 (`S2M02_Volatility_Targeting`)**: Computes 20-day annualized realized volatility and scales `risk_weight = min(max_weight, target_vol / realized_vol)` with the remainder allocated to cash/short-term bills.

## Execution

```bash
python .agents/skills/sm05-volatility-income/scripts/run_sm05.py --demo
```

Run with live `M01_Scraper` (TradingView + Yahoo Chart) data:

```bash
python .agents/skills/sm05-volatility-income/scripts/run_sm05.py --source m01-m02 --income-etfs AMEX:JEPI,NASDAQ:JEPQ --target-symbol SPY
```

Run a specific sub-strategy:

```bash
python .agents/skills/sm05-volatility-income/scripts/run_sm05.py --strategy s2m02 --target-vol 0.12 --output json
```

## Verification

Verify `risk_asset_weight_pct` and `cash_weight_pct` sum to `100%` in S2M02, and check `total_return_pct` vs `distribution_yield_pct` in S2M01 to avoid principal-erosion traps.
