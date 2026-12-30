---
name: m04-strategy-validator
description: >-
  Validate all M03_Strategy strategies across representative, exceptional, and
  discovered scenarios, detect M03 strategy changes, and generate Strategy Evaluation
  Reports (Markdown & JSON).
---

# M04 | Strategy Validator

Validates all `M03_Strategy` sub-strategies (`SM01`~`SM05`) using `scripts/m04_core/strategy_adapter.py` and `scripts/m04_core/lifecycle_manager.py`.

## Execution
```bash
# Check M03 changes & triggers
python scripts/run_paper_trading.py check-triggers

# Full validation + save evaluation report
python scripts/run_paper_trading.py validate --source auto --save-report
```
