# TradingHarness Claude Code Guide

`TradingHarness` unifies six quantitative trading modules (`M01_Scraper` ~ `M06_Monitor`) with strict safety invariants and multi-module recursive learning.

## Non-Negotiable Safety Rules
- Never send live brokerage orders (`--live --submit-api`), transfer funds, or print/commit `.env` or `.cache/kis_token*.json` secrets.
- Never feed `SYNTHETIC` or `FALLBACK` data into `M05_InvestmentExecutor` or `M06_Monitor`.
- Never weaken assertions, skip tests, or swallow exceptions (`try/except pass`).

## Root Orchestration Entrypoints
- `scripts/run_harness.py` (`status`, `test-all`, `lessons`, `cycle`)
- `scripts/run_all_tests.py` (M01~M06 contract audit + M03~M06 test suites)
- `scripts/lessons_aggregator.py` (M04 + M05 + M06 recursive lessons learned)
- `scripts/scheduled_cycle.py` (15-minute background monitor + live execution wrapper; test with `--dry-run` only)

## Skills & Agents
- Root skill: `.claude/skills/trading-harness-ops/SKILL.md` (mirrors `.agents/skills/trading-harness-ops/SKILL.md`)
- Root agents: `.claude/agents/harness-orchestrator.md`, `.claude/agents/recursive-improver.md`
- Module-level skills & guides: `M01_Scraper/.agents/skills/` ~ `M06_Monitor/.agents/skills/` (consult the target module's `AGENTS.md` / `SKILL.md` when working inside a module)
