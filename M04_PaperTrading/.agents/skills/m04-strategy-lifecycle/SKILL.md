---
name: m04-strategy-lifecycle
description: >-
  Manage M03 strategy lifecycle verdicts (ACTIVE, WATCH, IMPROVE, RETIRE),
  run 70/30 Walk-Forward parameter optimization with overfitting guard, and
  identify NEW_CANDIDATE strategies for uncovered market regimes.
---

# M04 | Strategy Lifecycle Governance

Implements [Strategy_Lifecycle_Governance.md](../../../docs/Strategy_Lifecycle_Governance.md) via `scripts/m04_core/lifecycle_manager.py`.

## Execution
```bash
# Single strategy walk-forward optimization
python scripts/run_paper_trading.py improve --strategy S2M03_GARP_Earnings_Momentum

# Recursive lifecycle loop with fresh data per iteration, lessons-learned audit, and breakpoints
python scripts/run_paper_trading.py recursive --source auto --max-iter 5 --patience 2
```
