# TradingHarness Agent Guide

`TradingHarness` unifies six quantitative trading modules (`M01_Scraper` ~ `M06_Monitor`) with strict safety invariants and multi-module recursive learning.

## Non-Negotiable Safety Rules
- Never send live brokerage orders (`--live --submit-api`), transfer funds, or print/commit `.env` or `.cache/kis_token*.json` secrets.
- Never feed `SYNTHETIC` or `FALLBACK` data into `M05_InvestmentExecutor` or `M06_Monitor`.
- Never weaken assertions, skip tests, or swallow exceptions (`try/except pass`).

## Root Orchestration Entrypoints
- `scripts/run_harness.py` (`status`, `test-all`, `lessons`, `cycle`)
- `scripts/run_all_tests.py` (M01~M06 contract audit + M03~M06 test suites)
- `scripts/lessons_aggregator.py` (M04 + M05 + M06 recursive lessons learned)
- `.agents/skills/trading-harness-ops/SKILL.md`
- `.agents/agents/harness-orchestrator.md`, `.agents/agents/recursive-improver.md`
