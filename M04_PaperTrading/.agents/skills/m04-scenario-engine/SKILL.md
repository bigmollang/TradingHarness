---
name: m04-scenario-engine
description: >-
  Build representative (Bull, Bear, Stagflation, Sideways, High-Vol, M01 Actual)
  and exceptional tail-risk (Flash Crash, Rate Shock, FX Crisis, Earnings Gap)
  scenarios anchored to M01_Scraper market data.
---

# M04 | Scenario Engine

Implements [Scenario_Catalog.md](../../../docs/Scenario_Catalog.md) via `scripts/m04_core/scenario_engine.py` and `scripts/m04_core/m01_data_provider.py`.

## Scenario Groups
1. **Representative (6)**: `REP_BULL_TREND`, `REP_BEAR_RECESSION`, `REP_STAGFLATION`, `REP_SIDEWAYS_RANGE`, `REP_HIGH_VOL_ROTATION`, `REP_M01_ACTUAL_WINDOW`.
2. **Exceptional (4)**: `EXC_FLASH_CRASH_LIQUIDITY`, `EXC_RATE_SHOCK`, `EXC_FX_CRISIS`, `EXC_EARNINGS_GAP_SHOCK`.
3. **Discovered (`DISC_*`)**: Auto-registered from `M01_Scraper` market anomalies in `scenarios/discovered_scenarios.json`.
