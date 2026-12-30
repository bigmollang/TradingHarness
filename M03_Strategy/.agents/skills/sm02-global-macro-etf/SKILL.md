---
name: sm02-global-macro-etf
description: >-
  Execute SM02 Global Macro ETF strategies: S2M01 All-Weather Allocation across
  4 Growth x Inflation regimes and yield-curve duration, S2M02 Value Chain &
  Geopolitical Theme screening (HS-code exports, GDP growth, pricing power), and
  S2M03 FX Tactical hedging ((H) vs unhedged) from USD/KRW, rate spreads, and DXY.
  Use when allocating macro ETFs, adjusting bond duration, or managing FX exposure.
---

# SM02 | Global Macro ETF (글로벌 매크로)

Implements [SM02_Global_Macro_ETF.md](../../../SM02_Global_Macro_ETF/SM02_Global_Macro_ETF.md)
and its three sub-strategies:

- **S2M01 (`S2M01_All_Weather_Allocation`)**: Classifies the macro regime (`Growth ↑/↓ × Inflation ↑/↓`), outputs target ETF weights (Equities, Long/Short Treasuries, TIPS, Gold, Commodities), and checks rebalancing drift thresholds.
- **S2M02 (`S2M02_Value_Chain_Geopolitical`)**: Ranks supply-chain bottleneck themes using HS-code export growth, country GDP growth, and pricing power (gross margin trend).
- **S2M03 (`S2M03_FX_Tactical`)**: Determines currency-hedged `(H)` vs unhedged ETF allocation based on `USD/KRW` historical percentile, KR-US rate spread, and `DXY`.

## Execution

```bash
python .agents/skills/sm02-global-macro-etf/scripts/run_sm02.py --demo
```

Run with live `M01_Scraper` FX/macro data:

```bash
python .agents/skills/sm02-global-macro-etf/scripts/run_sm02.py --source m01-m02 --fx-days 365
```

Run a specific sub-strategy:

```bash
python .agents/skills/sm02-global-macro-etf/scripts/run_sm02.py --strategy s2m01 --input macro.json --output json
```

## Verification

Verify the detected `regime` and `rebalance_needed` flags in `S2M01`, top-ranked themes in `S2M02`, and `recommended_hedge_ratio_pct` in `S2M03`.
