---
name: m05-m03-strategy-feedback
description: >-
  Generate strategy classification, improvement, new-candidate identification, and
  retirement directives from M05 live monthly evaluations, strictly delegating all
  strategy mutations to M03_Strategy.
---

# M05 | M03-Only Strategy Governance Handoff

Implements the M03-exclusive strategy modification boundary in [Monthly_Evaluation_and_M03_Governance.md](../../../docs/Monthly_Evaluation_and_M03_Governance.md).

## Governance Rule
- M05 live evaluations (`state/live_strategy_overrides.json`) take priority over M04 paper evaluations.
- M05 outputs `reports/m03_strategy_directives_YYYY-MM.json` (`CLASSIFY_FAVORABLE`, `IMPROVE`, `IDENTIFY_NEW`, `RETIRE`).
- **All strategy edits, additions, classifications, and retirements MUST be executed only inside `../M03_Strategy`.**
