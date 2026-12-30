---
name: sm06-research-innovation-alpha
description: >-
  Execute SM06 Research & Innovation Alpha strategies: S2M01 R&D Project & Paper
  Funding Dominance (comparing peer companies' national R&D projects and paper funding
  share, e.g. NPU projects) and S2M02 Frontier Paper & Tech-Roadmap Bottleneck
  Beneficiary Discovery (mapping breakthrough papers and underappreciated roadmap
  enablers such as tactile sensors to listed beneficiaries). Use when evaluating R&D
  leadership, academic paper breakthroughs, or hidden tech-roadmap bottlenecks.
---

# SM06 | Research & Innovation Alpha (연구·논문·혁신 알파 전략)

Implements [SM06_Research_Innovation_Alpha.md](../../../SM06_Research_Innovation_Alpha/SM06_Research_Innovation_Alpha.md)
and its two sub-strategies:

- **S2M01 (`S2M01_RnD_Project_Funding`)**: Compares peer companies' national R&D project counts and paper-funding share for a target technology keyword (powered by `M01_Scraper/scrapers/research_paper_scraper.py` + `M02_Analyzer/SM06_Innovation_Causal_Analysis`).
- **S2M02 (`S2M02_Frontier_Paper_Beneficiary`)**: Evaluates breakthrough academic papers and underappreciated tech-roadmap bottleneck enablers to rank listed commercial beneficiaries.

## Execution

```bash
python .agents/skills/sm06-research-innovation-alpha/scripts/run_sm06.py --demo
```

Run with live `M01_Scraper` + `M02_Analyzer` (`SM06_Innovation_Causal_Analysis`) data:

```bash
python .agents/skills/sm06-research-innovation-alpha/scripts/run_sm06.py --source m01-m02 --tech-keyword "NPU" --peers "SK하이닉스,삼성전자" --paper-query "tactile sensor physical AI"
```

## Verification

Verify `leader` and `peer_share_pct` in `S2M01` and `beneficiary_score` / `passed` in `S2M02`.
