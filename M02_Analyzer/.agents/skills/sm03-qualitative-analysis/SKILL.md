---
name: sm03-qualitative-analysis
description: Run qualitative equity & moat analysis (Porter's 5 Forces, Economic Moat, Value Chain Bottlenecks, Management & Governance) combining M01_Scraper live signals with SM01_Geographic profiles. Use when assessing competitive advantage, pricing power, or governance/dilution risk.
---

# SM03 Qualitative Analysis Skill

Automates all 4 qualitative sub-modules in `SM03_Qualitative_Analysis/` using `M01_Scraper` (TradingView GPM/ROIC/Dividend, Open DART `shareholders` & `disclosures`, Google News RSS) and `SM01_Geographic`.

## Sub-Modules Covered
- **S2M01 Industry Structure**: Porter's 5 Forces scorecard + GPM pricing-power proxy.
- **S2M02 Economic Moat**: Wide/Narrow/None rating backed by GPM durability and ROIC-WACC evidence.
- **S2M03 Value Chain**: Upstream/Midstream/Downstream position, key suppliers/customers, export dependency.
- **S2M04 Management & Governance**: Dividend yield/TSR, Open DART major shareholder ownership, and automatic CB/rights-issue (`유상증자`/`전환사채`) dilution alert scan.

## Quick Execution

```powershell
# Full qualitative & governance report (Global)
python SM03_Qualitative_Analysis/sm03_qual.py --ticker NASDAQ:NVDA --mode all

# Full qualitative & governance report (Korean stock with Open DART shareholder & dilution check)
python SM03_Qualitative_Analysis/sm03_qual.py --ticker KRX:005930 --corp-code 00126380 --year 2025 --mode all

# Check governance & dilution risk only
python SM03_Qualitative_Analysis/sm03_qual.py --ticker KRX:000660 --corp-code 00164779 --mode governance
```
