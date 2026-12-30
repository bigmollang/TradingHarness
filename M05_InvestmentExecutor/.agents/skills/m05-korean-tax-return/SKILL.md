---
name: m05-korean-tax-return
description: >-
  Calculate monthly investment returns after brokerage fees and 2026 South Korean
  taxes (securities transaction tax, overseas capital gains, dividend withholding,
  and comprehensive financial income tax at 100M KRW earned income baseline).
---

# M05 | Korean Tax & Fee Return Calculator

Implements [Korean_Tax_and_Fee_Model.md](../../../docs/Korean_Tax_and_Fee_Model.md) via `scripts/m05_core/tax_and_fee.py`.

## Key Rules
- User earned income baseline: `100,000,000 KRW` (근로소득 1억 원)
- Domestic stocks: 0.20% transaction tax on sell; retail capital gains exempt
- Domestic ETFs: 0% transaction tax; overseas/derivative ETFs subject to 15.4% dividend tax
- Overseas stocks: 2,500,000 KRW annual deduction, then 22% separate capital gains tax
- Comprehensive financial income (>20M KRW/yr): combined with 100M KRW earned income (26.4%~38.5% marginal rate)
