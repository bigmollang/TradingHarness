# M03_Strategy Workspace Rules

## Mandatory M01 / M02 Dependency & Auto-Improvement Rule

Every strategy in `M03_Strategy` must source its raw market/macro/disclosure data from **`../M01_Scraper`** and its quantitative/qualitative/macro/leading analysis from **`../M02_Analyzer`**.

Whenever a strategy is added, modified, or refined (including any `*.md` under `SM01`–`SM05`, `strategy_methods.json`, `.agents/skills/sm*`, or `scripts/m03_core/m01_m02_provider.py`):

1. **Audit M01 / M02 Coverage First**:
   Run `python scripts/check_m01_m02_contract.py` to verify that every strategy metric and input has a valid `M01_Scraper` data source and `M02_Analyzer` analysis function.
2. **Update `M01_Scraper` When Data Is Missing**:
   If a strategy requires new raw data, TradingView columns, macro series, or disclosure fields not yet supported by `M01_Scraper`, update `../M01_Scraper/scrapers/` first.
3. **Update `M02_Analyzer` When Analysis Is Missing**:
   If a strategy requires new valuation, qualitative, macro regime, or event-driven/alternative calculations not yet supported by `M02_Analyzer`, add or extend the corresponding module in `../M02_Analyzer/` (`SM02`–`SM05`) first.
4. **Update Contract, Provider & Tests**:
   Register the new metric/mapping in `scripts/check_m01_m02_contract.py` and `scripts/m03_core/m01_m02_provider.py`, then run:
   - `python scripts/check_m01_m02_contract.py`
   - `python -m unittest discover -s tests -v`
