---
name: m05-monthly-evaluator
description: >-
  Run start-of-month Win/Loss evaluation for overall portfolio and each strategy,
  perform Executor self-evaluation and monthly lessons learned regardless of Win/Loss,
  and enforce M05 live evaluation priority over M04 paper trading.
---

# M05 | Monthly Evaluator & Executor Evolution

Implements [Monthly_Evaluation_and_M03_Governance.md](../../../docs/Monthly_Evaluation_and_M03_Governance.md) via `scripts/m05_core/monthly_evaluator.py`.

## Execution
```bash
python scripts/run_executor.py evaluate-month --month 2026-12
```
