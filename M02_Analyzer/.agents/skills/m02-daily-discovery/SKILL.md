---
name: m02-daily-discovery
description: Run full M02_Analyzer daily global stock discovery integrating SM01 (geopolitics), SM02 (quant/trend), SM04 (leading), SM05 (macro regime), and AI-driven SM03/SM06 qualitative evaluation with dynamic weights to output Long/Medium/Short top 3 picks each (9 total).
---

# M02 Daily Global Stock Discovery Skill

## Dynamic Weighting & AI Qualitative Workflow
1. **Stage 1 — Quantitative + Macro + Geopolitical Pass**:
   - Run from `M02_Analyzer/`:
     ```bash
     python -B daily_discovery.py --force
     ```
   - This automatically integrates:
     - `SM05_Macro_Analysis`: Global growth, inflation, yield curve, FX regime
     - `SM01_Geographic`: Country political stability & geopolitical/diplomatic relations
     - `SM02_Quantitative_Analysis`: 7-market screening (`korea`, `america`, `japan`, `hongkong`, `china`, `uk`, `germany`)
     - `SM04_Leading_Alternative_Analysis`: Consensus & leading signals
   - Outputs `reports/discovery_ai_review_packet.json` for AI qualitative review.
   - Dynamic weights automatically incorporate:
     - **Market Situation** (`SM05` macro regime)
     - **Geopolitics & Diplomacy** (`SM01` stability & conflict relations)
     - **Industry Status** (sector cycle, innovation tilt, `SM04` leading signals)
     - **FX / Currency Risk** (`USD/KRW` percentile for overseas picks)
     - **Volatility, Leverage & Overextension** (`vol_20d_pct`, `debt_ratio_pct`, `ret_6m_pct`)
     - **Self-Learning Feedback** (`M05` `executor_lessons.json` cost/verdict + `M06` `lessons_learned.json` gain/loss factor memory)

2. **Stage 2 — AI Qualitative Evaluation (Mandatory)**:
   - Read `reports/discovery_ai_review_packet.json`.
   - Use `sm03-qualitative-analysis` and `sm06-innovation-causal-analysis` (reading raw news headlines/articles and research papers directly) to evaluate:
     - **Market Situation**: Liquidity, rate-path sensitivity, risk-on/off tilt
     - **Geopolitics & Diplomacy**: Tariffs, export controls, alliances, regional conflicts
     - **Industry Status**: Capex cycle, supply-chain bottlenecks, pricing power
   - Write qualitative scores (`sm03_score`, `sm06_score`, `note`) and optional `weight_overrides` / `global_weight_overrides` to `M02_Analyzer/reports/ai_qualitative_overrides.json`.

3. **Stage 3 — Finalize Top 9 Picks & Markdown Report**:
   - Re-run `python -B daily_discovery.py --force` to apply `ai_qualitative_overrides.json` and regenerate:
     - `reports/daily_discovery.json` (consumed by `M03_Strategy` and `M04_PaperTrading`)
     - `reports/daily_discovery_latest.md` (with selection rationale, dynamic weights, and target price/date forecasts)
