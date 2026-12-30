---
name: m03-universal-rules
description: >-
  Apply M03_Strategy universal investment rules (max risk per trade 0.5-2% NAV,
  MDD circuit breaker, ATR/volatility position sizing, Risk/Reward check,
  net return after fees/tax/slippage, and ADTV liquidity limits) before executing
  any trade or strategy. Use when sizing positions, validating trade plans, or
  checking portfolio drawdown limits.
---

# M03 Universal Investment Rules

Enforces the survival and capital allocation rules from
[Universal_Investment_Rules.md](../../../Universal_Investment_Rules.md).

## Core Rules Implemented

1. **Max Risk per Trade**: Limits single-trade loss to `0.5% - 2.0%` of portfolio NAV.
2. **MDD Circuit Breaker**: Scales exposure to `50%` at `70%` of MDD limit and `25%` (halt new entries) if `current_drawdown <= mdd_limit` (default `-15%`).
3. **Volatility / ATR Position Sizing**: Sizes positions inversely to stop distance (`entry - stop`) or `2 × ATR`.
4. **Net Return & Liquidity**: Deducts round-trip fees, sell tax, and slippage, and caps position size at `5%` of ADTV.

## Execution

Run the validation script with `--demo` or a JSON trade plan:

```bash
python .agents/skills/m03-universal-rules/scripts/check_trade_rules.py --demo
```

Or evaluate a specific trade plan via CLI flags:

```bash
python .agents/skills/m03-universal-rules/scripts/check_trade_rules.py \
  --ticker 005930.KS --entry 70000 --target 82000 --stop 65000 --nav 100000000
```

## Verification

Confirm `"approved": true` (or inspect `"warnings"`) in the output before placing orders.
