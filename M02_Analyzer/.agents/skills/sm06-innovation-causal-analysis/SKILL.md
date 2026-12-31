---
name: sm06-innovation-causal-analysis
description: Identify frontier R&D projects, academic papers, and second-order news catalysts via M01_Scraper + SM06 scripts, and perform AI-driven qualitative evaluation of articles and research findings.
---

# SM06 Innovation & Causal Analysis Skill

## Role Division: Script Identification vs. AI Qualitative Evaluation
1. **Script Identification (`sm06_innovation_causal.py`)**:
   - Collects raw evidence from OpenAlex papers, NTIS R&D projects, and Google News RSS (`--mode paper|rnd|causal`).
   - Computes baseline quantitative metrics (citation counts, R&D peer share, article volume).
2. **AI Qualitative Evaluation (Performed Directly by the AI Agent)**:
   - The AI agent **must read** the collected paper titles/abstracts/funders and news headlines/summaries in the script output (`sample_papers`, `sample_articles`, `ai_review_packet`).
   - Evaluate qualitatively:
     - **Causal Chain Validity**: Is the economic/political incentive chain logically sound, or merely hype?
     - **Commercialization Horizon**: Short-term (1–4 weeks catalyst), Medium-term (1–6 months earnings inflection), or Long-term (6–12+ months structural moat).
     - **Bottleneck & Beneficiary Verification**: Which specific listed companies hold an irreplaceable bottleneck?
     - **Counter-Thesis & Risks**: Substitution risk, capex delay, or regulatory headwinds.
   - Pass the AI qualitative summary via `--ai-notes "..."` when generating the final SM06 Markdown report.

## Standard Commands (run from `M02_Analyzer/`)
- Frontier paper discovery: `python -B SM06_Innovation_Causal_Analysis/sm06_innovation_causal.py --mode paper --query "HBM packaging"`
- National R&D dominance: `python -B SM06_Innovation_Causal_Analysis/sm06_innovation_causal.py --mode rnd --query "NPU" --peers "SK하이닉스,삼성전자"`
- News causal-chain scan: `python -B SM06_Innovation_Causal_Analysis/sm06_innovation_causal.py --mode causal --query "AI data center power"`
