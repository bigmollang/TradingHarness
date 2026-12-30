---
name: m05-capital-deposit-allocator
description: >-
  Estimate required investment capital, request user deposit, confirm actual
  deposited balance from user feedback, and allocate capital across strategies
  based on M04 evaluation results, current market scenario, and M05 live priority.
---

# M05 | Capital Sizing, Deposit Confirmation & Scenario Allocation

Implements [Capital_Sizing_and_Allocation.md](../../../docs/Capital_Sizing_and_Allocation.md) via `scripts/m05_core/capital_allocator.py`.

## Workflow
1. Estimate required capital and generate deposit request:
```bash
python scripts/run_executor.py request-deposit
```
2. Wait for user feedback on whether deposit was completed and the actual amount.
3. Record confirmed deposit:
```bash
python scripts/run_executor.py confirm-deposit --confirmed --amount 15000000 --note "User confirmed transfer"
```
4. Allocate capital across strategies:
```bash
python scripts/run_executor.py allocate
```
