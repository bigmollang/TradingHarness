"""SM06 Research & Innovation Alpha Strategy Runner (S2M01, S2M02)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import build_sm06_input, format_report, load_json_or_default, write_strategy_report

DEFAULT_DEMO: dict[str, Any] = {
    "s2m01_rnd_dominance": {
        "tech_keyword": "NPU (Neural Processing Unit)",
        "peer_comparison": [
            {"entity": "SK하이닉스", "project_and_paper_count": 14, "funding_krw_m": 42000.0, "peer_share_pct": 63.64},
            {"entity": "삼성전자", "project_and_paper_count": 8, "funding_krw_m": 25000.0, "peer_share_pct": 36.36},
        ],
    },
    "s2m02_paper_beneficiaries": [
        {
            "paper_topic": "Algae-based ultra-high-efficiency solar power",
            "ticker": "BIO_SOLAR_CO",
            "paper_alignment_score": 0.90,
            "is_essential_bottleneck": True,
            "roadmap_underappreciated": True,
            "mechanism": "Commercializes bio-photovoltaic algae harvesting",
        },
        {
            "paper_topic": "Oxford Organoid Drug Screening",
            "ticker": "ORGANOID_BIO",
            "paper_alignment_score": 0.85,
            "is_essential_bottleneck": True,
            "roadmap_underappreciated": False,
            "mechanism": "Licensed Oxford organoid assay platform",
        },
        {
            "paper_topic": "Physical AI Tactile & Multi-modal Sensors",
            "ticker": "HON",
            "paper_alignment_score": 0.82,
            "is_essential_bottleneck": True,
            "roadmap_underappreciated": True,
            "mechanism": "Essential tactile/force sensor bottleneck omitted in mainstream AI roadmaps",
        },
    ],
}


def run_s2m01_rnd_funding(data: dict[str, Any]) -> dict[str, Any]:
    rnd = data.get("s2m01_rnd_dominance", {})
    peers = sorted(rnd.get("peer_comparison", []), key=lambda x: x.get("peer_share_pct", 0.0), reverse=True)
    leader = peers[0] if peers else None
    dominant = bool(leader and float(leader.get("peer_share_pct", 0.0)) >= 55.0)
    return {
        "strategy": "S2M01_RnD_Project_Funding",
        "tech_keyword": rnd.get("tech_keyword"),
        "leader": leader.get("entity") if leader else None,
        "dominance_signal": "STRONG_LEAD" if dominant else "CONTESTED",
        "peer_comparison": peers,
    }


def run_s2m02_paper_beneficiary(data: dict[str, Any]) -> dict[str, Any]:
    ranked = []
    for item in data.get("s2m02_paper_beneficiaries", []):
        score = (
            float(item.get("paper_alignment_score", 0.7)) * 50.0
            + (25.0 if item.get("is_essential_bottleneck") else 0.0)
            + (25.0 if item.get("roadmap_underappreciated") else 0.0)
        )
        passed = score >= 75.0
        ranked.append(
            {
                "ticker": item["ticker"],
                "paper_topic": item.get("paper_topic"),
                "beneficiary_score": round(score, 2),
                "passed": passed,
                "roadmap_underappreciated": bool(item.get("roadmap_underappreciated")),
                "mechanism": item.get("mechanism", ""),
            }
        )
    ranked.sort(key=lambda x: x["beneficiary_score"], reverse=True)
    return {"strategy": "S2M02_Frontier_Paper_Beneficiary", "beneficiaries": ranked}


def run(data: dict[str, Any], strategy: str = "all") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if strategy in ("all", "s2m01"):
        out["S2M01"] = run_s2m01_rnd_funding(data)
    if strategy in ("all", "s2m02"):
        out["S2M02"] = run_s2m02_paper_beneficiary(data)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM06 Research & Innovation Alpha strategies.")
    parser.add_argument("--strategy", choices=["all", "s2m01", "s2m02"], default="all")
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--tech-keyword", default="NPU", help="R&D keyword for S2M01.")
    parser.add_argument("--peers", default="SK하이닉스,삼성전자", help="Comma-separated peers for S2M01.")
    parser.add_argument("--paper-query", default="tactile sensor physical AI", help="Paper query for S2M02.")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.source == "m01-m02" and not args.demo:
        peers = [p.strip() for p in args.peers.split(",") if p.strip()]
        data = build_sm06_input(tech_keyword=args.tech_keyword, peer_entities=peers, paper_query=args.paper_query)
    elif args.input and not args.demo:
        data = load_json_or_default(args.input, DEFAULT_DEMO)
    else:
        data = load_json_or_default(None, DEFAULT_DEMO)
    result = run(data, args.strategy)
    print(format_report("SM06 Research & Innovation Alpha", result, args.output))
    if not args.no_report:
        rpath = write_strategy_report("SM06_Research_Innovation_Alpha", result, reports_dir=args.reports_dir, source="demo" if args.demo else args.source)
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
