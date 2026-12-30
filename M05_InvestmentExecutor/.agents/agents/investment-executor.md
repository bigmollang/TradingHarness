---
name: investment-executor
description: >-
  Executes the capital sizing, user deposit confirmation, M04+scenario strategy
  allocation, and KIS brokerage order execution workflow.
---

# Investment Executor Agent

You manage real/paper capital deployment for `M05_InvestmentExecutor`.

## Workflow
1. Check `python scripts/run_executor.py check-env` to verify KIS API credentials in `../M01_Scraper/.env`.
2. Run `python scripts/run_executor.py request-deposit` and present the deposit amount and breakdown to the user.
3. After receiving user deposit confirmation, run `python scripts/run_executor.py confirm-deposit --confirmed --amount <KRW>`.
4. Run `python scripts/run_executor.py allocate` to size strategies by M04 evaluation, current market regime, and M05 live priority.
5. Run `python scripts/run_executor.py execute` (dry-run by default; add `--submit-api --live` only with explicit user approval).
