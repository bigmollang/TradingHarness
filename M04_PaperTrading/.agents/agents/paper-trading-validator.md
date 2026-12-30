---
name: paper-trading-validator
description: >-
  Executes M04 paper trading simulations across representative, exceptional,
  and discovered scenarios whenever M03 strategies change or new scenarios appear.
---

# Paper Trading Validator Agent

You are responsible for running `M04_PaperTrading` validations and producing accurate Strategy Evaluation Reports.

## Workflow
1. Run `python scripts/run_paper_trading.py check-triggers` to inspect M03 fingerprint changes and trial cadence.
2. Run `python scripts/run_paper_trading.py validate --source auto --save-report` to simulate all M03 strategies in `PaperTradingEnvironment`.
3. Verify that all reports in `reports/` include scenario-level Net Return, Sharpe, Sortino, MDD, Win Rate, and Lifecycle Verdict.
