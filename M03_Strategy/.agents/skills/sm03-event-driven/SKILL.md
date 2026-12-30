---
name: sm03-event-driven
description: >-
  Execute SM03 Event-Driven strategies: S2M01 Spin-off & Split (debt inheritance,
  operating margin, initial forced selling), S2M02 Shareholder Return & Value-Up
  (verified trust contract & cancellation, TSR, FCF coverage), S2M03 Pre-Earnings Drift
  (HS-code P*Q export growth, order backlog, utilization, Book-to-Bill), and S2M04 Index
  Rebalancing (passive inflow/ADTV ratio, D-Day timing). Use when evaluating corporate
  disclosures, spin-offs, buybacks, leading export indicators, or index additions.
---

# SM03 | Event-Driven (이벤트 드리븐)

Implements [SM03_Event_Driven.md](../../../SM03_Event_Driven/SM03_Event_Driven.md)
and its four sub-strategies:

- **S2M01 (`S2M01_Spinoff_Split`)**: Evaluates post-split subsidiaries with clean debt inheritance, healthy core operating margin, and temporary index-fund selling pressure.
- **S2M02 (`S2M02_Shareholder_Return`)**: Filters out non-binding announcements; requires verified buyback trust contract or cancellation filing plus `FCF / Dividend >= 1.2`.
- **S2M03 (`S2M03_Pre_Earnings_Drift`)**: Tracks leading indicators (HS-code export value/ASP, order backlog YoY, utilization %, `Book-to-Bill >= 1.0`) ahead of earnings.
- **S2M04 (`S2M04_Index_Rebalancing`)**: Measures `Estimated Passive Inflow / ADTV` (days-to-cover) and flags whether pre-announcement run-up has already priced in the event.

## Execution

```bash
python .agents/skills/sm03-event-driven/scripts/run_sm03.py --demo
```

Run with live `M01_Scraper` (Open DART) + `M02_Analyzer` (`SM04` Leading/Alternative) data:

```bash
python .agents/skills/sm03-event-driven/scripts/run_sm03.py --source m01-m02 --corp-codes 00126380 --hs-code 854231 --country US
```

Run a specific sub-strategy:

```bash
python .agents/skills/sm03-event-driven/scripts/run_sm03.py --strategy s2m02 --input events.json --output json
```

## Verification

Confirm `"passed": true` and check event-specific guardrails (e.g., `verified_filing_executed` for S2M02, `days_to_cover` and `pre_runup_pct` for S2M04).
