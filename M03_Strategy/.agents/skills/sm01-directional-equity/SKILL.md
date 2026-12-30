---
name: sm01-directional-equity
description: >-
  Execute SM01 Directional Equity strategies: S2M01 Value/Quality Long (PER, PBR,
  EV/EBITDA, ROE, ROIC-WACC spread, Margin of Safety), S2M02 Long + Inverse Hedge
  (net exposure, beta-adjusted hedge ratio, pair rotation), and S2M03 GARP & Earnings
  Momentum (PEG <= 1.0, EPS revision, YoY revenue growth, earnings surprise). Use when
  screening equities, sizing long-inverse hedged books, or ranking GARP candidates.
---

# SM01 | Directional Equity (주식 방향성 전략)

Implements [SM01_Directional_Equity.md](../../../SM01_Directional_Equity/SM01_Directional_Equity.md)
and its three sub-strategies:

- **S2M01 (`S2M01_Value_Quality_Long`)**: Screens undervalued, high-ROE/ROIC moat equities with positive `ROIC - WACC` spread and DCF Margin of Safety.
- **S2M02 (`S2M02_Long_Inverse_Hedge`)**: Computes beta-adjusted inverse ETF hedge ratio, net exposure, and intra-sector pair rotation signals.
- **S2M03 (`S2M03_GARP_Earnings_Momentum`)**: Filters `PEG <= 1.0` growth stocks with positive 1M/3M EPS revisions, YoY revenue growth, and earnings surprise.

## Execution

```bash
python .agents/skills/sm01-directional-equity/scripts/run_sm01.py --demo
```

Run with live `M01_Scraper` + `M02_Analyzer` (`SM02` Quant + `SM03` Qual) data (defaults to Mid/Small-Cap discovery when `--tickers` is omitted):

```bash
python .agents/skills/sm01-directional-equity/scripts/run_sm01.py --source m01-m02 --cap-tier mid-small --market korea
python .agents/skills/sm01-directional-equity/scripts/run_sm01.py --source m01-m02 --tickers KRX:005930,NASDAQ:NVDA
```

Run a specific sub-strategy with custom JSON input:

```bash
python .agents/skills/sm01-directional-equity/scripts/run_sm01.py --strategy s2m01 --input my_equities.json --output json
```

## Verification

Verify that each selected candidate includes `margin_of_safety_pct` (S2M01), `hedge_ratio` / `net_exposure` (S2M02), or `peg` / `eps_revision_1m_pct` (S2M03), and passes `m03-universal-rules` sizing before execution.
