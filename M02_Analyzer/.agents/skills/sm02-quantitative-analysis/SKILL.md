---
name: sm02-quantitative-analysis
description: Run quantitative equity analysis (Financial Statements, Relative Multiples, DCF/S-RIM Intrinsic Value, DuPont & ROIC-WACC Spread) using M01_Scraper live market and Open DART data. Use when evaluating a stock's financial health, fair value, or capital efficiency.
---

# SM02 Quantitative Analysis Skill

Automates all 4 quantitative sub-modules in `SM02_Quantitative_Analysis/` using live data from `M01_Scraper` (`global_market_scraper.py fundamentals` + `opendart_scraper.py financials-full`).

## Sub-Modules Covered
- **S2M01 Financial Statements**: Income Statement (GPM, OPM, NPM, EPS), Balance Sheet (Net Debt, D/E, Current Ratio), Cash Flow (FCF, FCF Margin, OCF/OP ratio via Open DART).
- **S2M02 Relative Valuation**: Trailing & Forward PER, EV/EBITDA, PEG (< 1.0 check), PBR, PSR, ROE vs PBR matrix.
- **S2M03 Absolute Valuation**: 5-Year DCF with CAPM WACC (live Beta), Bull/Base/Bear sensitivity matrix, 20%+ Margin of Safety check, and S-RIM.
- **S2M04 Capital Efficiency**: DuPont ROE decomposition and `ROIC - WACC` spread verdict.

## Quick Execution

```powershell
# Full quantitative report for a US/global stock
python SM02_Quantitative_Analysis/sm02_quant.py --ticker NASDAQ:NVDA --mode all --growth 18

# Full quantitative report for a Korean stock with Open DART OCF/CAPEX verification
python SM02_Quantitative_Analysis/sm02_quant.py --ticker KRX:005930 --corp-code 00126380 --year 2025 --mode all

# Run only DCF + S-RIM
python SM02_Quantitative_Analysis/sm02_quant.py --ticker NASDAQ:AAPL --mode dcf --growth 10
```

## Notes
- `M01_Scraper/.env` is loaded automatically for `OPENDART_API_KEY` when `--corp-code` is provided.
- Always pair quantitative output with `sm03-qualitative-analysis` and `sm04-leading-alternative-analysis` before making a directional stock call.
