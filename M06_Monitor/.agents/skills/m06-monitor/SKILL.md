---
name: m06-monitor
description: >-
  Run M06_Monitor feedback-loop workflows: compute dynamic market monitoring
  schedules (<= 1 business day per exchange via M01 market_hours), evaluate
  closed trades and periodic settlements against the BOK Base Rate, record
  gain/loss lessons and resolve factor conflicts, reverse-trace missed surges,
  and manage evidence-linked recursive upgrades for M01/M02/M03/M06.
---

# M06 Monitor Workflow

Use this skill whenever operating the `M06_Monitor` feedback loop. No custom subagent is required; execute the deterministic scripts in `scripts/` directly.

## 1. Dynamic Monitoring Schedule

Compute the next monitoring timestamp using the shorter of the market volatility regime (`normal`, `volatility_alert`, `event_surge`) and the `M03_Strategy` required interval, capped at **1 business day** per exchange (`KRX`, `US`, `JPX`, `LSE`):

```bash
python scripts/dynamic_scheduler.py --market KRX --regime normal --strategy-id SM01
python scripts/dynamic_scheduler.py --market US --regime volatility_alert --reserve-pending
python scripts/dynamic_scheduler.py --all-markets --regime normal
```

## 1.5 Active Cycle & Cross-Module Wake-Up Dispatch

Run the active monitoring cycle (respects `cycle_runner.enabled` and `next_check_kst` in `memory/cycle_state.json`) and wake up sibling modules (`M01_Scraper`, `M02_Analyzer`, `M03_Strategy`, `M04_PaperTrading`, `M05_InvestmentExecutor`) according to `cycle_runner.wake_up_rules` in `monitor_config.json`:

```bash
python scripts/monitor_cycle.py status
python scripts/monitor_cycle.py run --dry-run --force
python scripts/monitor_cycle.py run --regime event_surge
python scripts/monitor_cycle.py run --regime volatility_alert --reserve-pending
python scripts/monitor_cycle.py run --market-close
```

## 2. Performance Evaluation & Periodic Settlement

Evaluate every closed trade against the Bank of Korea Base Rate (`M01_Scraper/scrapers/ecos_scraper.py` or `monitor_config.json` fallback) and run periodic settlements (`monthly`, `quarterly`, `semi_annual`, `annual`):

```bash
python scripts/performance_evaluator.py evaluate-trade \
  --trade-id T20261230_01 --ticker 005930.KS --strategy-id SM01 \
  --entry-date 2026-11-01 --exit-date 2026-12-30 \
  --invested-krw 10000000 --pnl-krw 2200000 --is-surge-asset

python scripts/performance_evaluator.py settle \
  --period-type monthly --period-label 2026-12 \
  --start-date 2026-12-01 --end-date 2026-12-31
```

Inspect `highlights` in the output for `HIGHLIGHT_SURGE_CAPTURE` and `HIGHLIGHT_CRASH_BUY`.

## 3. Lessons Memory, Conflict Resolution & Missed Surges

Record gain/loss factors separately, detect factors appearing in both buckets, resolve conflicts (never delete), and log `T-5 ~ T-60` missed surge analyses:

```bash
python scripts/lessons_memory.py record-lesson \
  --type gain --factor-key rsi_breakout --trade-id T20261230_01 \
  --strategy-id SM01 --regime normal --description "Confirmed with volume"

python scripts/lessons_memory.py detect-conflicts

python scripts/lessons_memory.py resolve-conflict \
  --factor-key rsi_breakout --strategy composite_filter \
  --rule-summary "Require volume >= 1.5x 20D avg" \
  --required-filters volume_1.5x

python scripts/lessons_memory.py record-missed-surge \
  --id MS_202612_01 --ticker 000660.KS --surge-date 2026-12-20 \
  --surge-return-pct 28.5 --signals "DRAM spot rebound"
```

## 4. Recursive Module Upgrades

Propose, validate (OOS + Backtest), apply (after-hours only), and rollback upgrades across `M01_Scraper`, `M02_Analyzer`, `M03_Strategy`, and `M06_Monitor`:

```bash
python scripts/upgrade_manager.py propose \
  --id UP_202612_01 --target M02_Analyzer \
  --title "Add crash-buy solvency filter" \
  --summary "Block entries when interest coverage < 1.5" \
  --evidence T20261230_02

python scripts/upgrade_manager.py validate --id UP_202612_01 --oos-passed --backtest-passed
python scripts/upgrade_manager.py apply --id UP_202612_01
```
