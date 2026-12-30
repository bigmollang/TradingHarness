---
name: m05-trade-execution
description: >-
  Check M01_Scraper/.env for live brokerage API readiness (KIS Open API) and
  execute strategy-aligned trades with risk guardrails and dry-run/paper safety.
---

# M05 | Brokerage API Check & Trade Execution

Implements [Brokerage_Execution_and_Risk_Guardrails.md](../../../docs/Brokerage_Execution_and_Risk_Guardrails.md) via `scripts/m05_core/brokerage_client.py`.

## Execution
```bash
# 1. Inspect M01 .env brokerage API status (KIS, TOSS, NHPLUG, KIWOOM, KBSEC)
python scripts/run_executor.py check-env

# 2. Dry-run trade execution based on allocation_plan.json
python scripts/run_executor.py execute

# 3. Live order execution (requires KIS_ACCOUNT_NO and KIS_TRADING_MODE=live in M01 .env)
python scripts/run_executor.py execute --submit-api --live
```
