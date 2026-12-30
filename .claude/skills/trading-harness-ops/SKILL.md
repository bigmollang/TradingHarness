---
name: trading-harness-ops
description: Orchestrate the unified M01~M06 TradingHarness pipeline, enforce data_origin and kill-switch safety invariants, run contract/regression gates, and aggregate multi-module recursive lessons learned.
---

# TradingHarness Unified Operations

## Core Safety Invariants
1. **No Unintended Live Orders**: `live=False`, `dry_run=True` is the default. Live execution requires explicit `--live --submit-api`, complete `M01_Scraper/.env`, inactive `kill_switch.json`, and no active `m06_block_signal.json`.
2. **Data Origin Isolation**: `SYNTHETIC` and `FALLBACK` records are strictly blocked from entering `M05_InvestmentExecutor` and `M06_Monitor` evaluation/upgrade paths.
3. **Fail-Close Reconciliation & Intraday Guard**: Missing broker holdings or split-TP mismatches block execution; intraday upgrade overwrites are blocked fail-close when market hours cannot be verified.

## Standard Commands (run from `TradingHarness/`)
- Health & contract check: `python -B scripts/run_harness.py status`
- Full contract + regression gate: `python -B scripts/run_harness.py test-all`
- Multi-module lessons summary: `python -B scripts/run_harness.py lessons`
- Safe monitor cycle (dry-run): `python -B scripts/run_harness.py cycle --regime normal`
- Safe scheduled cycle (dry-run): `python -B scripts/scheduled_cycle.py --dry-run`
