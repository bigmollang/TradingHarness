# M06_Monitor Workspace Rules

## Core Responsibilities

`M06_Monitor` closes the feedback loop of the **Autonomous Financial OS**:
1. **Dynamic Monitoring (`scripts/dynamic_scheduler.py`)**: Never allow a monitoring gap longer than **1 business day** per exchange (`KRX`, `US`, `JPX`, `LSE`) using `../M01_Scraper/scrapers/market_hours.py`. Always pick the **shorter** interval between market volatility regime and `M03_Strategy` minimum required interval.
2. **Active Cycle & Wake-Up Dispatch (`scripts/monitor_cycle.py`)**: When `cycle_runner.enabled` is `true` in `monitor_config.json`, run the monitoring cycle on the dynamic schedule, evaluate triggers (`event_surge`, `volatility_alert`, `normal_market_close`, `missed_surge_detected`, `upgrade_validated_after_hours`), and wake up the corresponding sibling modules (`M01_Scraper`, `M02_Analyzer`, `M03_Strategy`, `M04_PaperTrading`, `M05_InvestmentExecutor`) in safe non-live mode unless explicitly overridden.
3. **Performance Evaluation (`scripts/performance_evaluator.py`)**: Benchmark every closed trade and periodic settlement (`monthly`, `quarterly`, `semi_annual`, `annual`) against the **Bank of Korea Base Rate** (`../M01_Scraper/scrapers/ecos_scraper.py`, with `monitor_config.json` fallback). Record both `%p` and KRW excess return, and tag `HIGHLIGHT_SURGE_CAPTURE` / `HIGHLIGHT_CRASH_BUY`.
4. **Lessons Memory & Conflict Resolution (`scripts/lessons_memory.py`)**: Store `gain_factors` and `loss_factors` separately in `memory/lessons_learned.json`. Never delete conflicting factors—resolve them via regime separation, composite filters, weight/sizing adjustment, or strategy scope limits. Reverse-trace missed surges (`T-5` to `T-60` business days) in `memory/missed_surges.json`.
5. **Recursive Upgrade Discipline (`scripts/upgrade_manager.py`)**:
   - Every upgrade proposal for `M01_Scraper`, `M02_Analyzer`, `M03_Strategy`, or `M06_Monitor` MUST link to `trade_id`, `settlement_id`, or `missed_surge_id`.
   - Never overwrite module logic during market hours (`allow_intraday_overwrite: false`).
   - Only apply upgrades that pass both Out-of-Sample (`oos_passed`) and Backtest (`backtest_passed`) gates, and always preserve a rollback snapshot in `upgrades/changelog.json`.

## Verification

Run unit tests after any script or schema change:
```bash
python -m unittest discover -s tests -v
```
