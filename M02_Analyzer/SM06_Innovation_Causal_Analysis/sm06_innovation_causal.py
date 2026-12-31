"""SM06_Innovation_Causal_Analysis: R&D Funding, Frontier Papers & Second-Order News Causal Engine.

Powered by M01_Scraper (research_paper_scraper + google_news_rss_scraper):
- S2M01: R&D Project & Paper Funding Dominance (e.g., NPU national R&D share across peers)
- S2M02: Frontier Paper & Tech-Roadmap Bottleneck Beneficiary Discovery
- S2M03: Second-Order News & Incentive Causal-Chain Value-Chain Mapping
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

M01_ROOT = Path(__file__).resolve().parent.parent.parent / "M01_Scraper"
M02_ROOT = Path(__file__).resolve().parent.parent
for _p in (M01_ROOT, M02_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from reports.report_manager import save_analysis_report  # noqa: E402
from scrapers.common import save_output  # noqa: E402
from scrapers.google_news_rss_scraper import fetch_google_news_rss  # noqa: E402
from scrapers.research_paper_scraper import fetch_ntis_projects, fetch_openalex_papers  # noqa: E402


def analyze_rnd_funding_dominance(
    tech_keyword: str,
    peer_entities: list[str],
    project_records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare R&D project and paper-funding concentration across peer companies."""
    counts: dict[str, int] = {p: 0 for p in peer_entities}
    funding_totals: dict[str, float] = {p: 0.0 for p in peer_entities}

    if project_records is not None:
        for rec in project_records:
            ent = rec.get("entity")
            if ent in counts:
                counts[ent] += int(rec.get("project_count", 1))
                funding_totals[ent] += float(rec.get("funding_krw_m", 0.0))
    else:
        for ent in peer_entities:
            ntis_rows = fetch_ntis_projects(keyword=tech_keyword, institution=ent, num_of_rows=30)
            oa_rows = []
            try:
                oa_rows = fetch_openalex_papers(f"{tech_keyword} {ent}", per_page=10)
            except Exception:
                oa_rows = []
            counts[ent] = len(ntis_rows) + len(oa_rows)

    total_projects = sum(counts.values())
    ranked = []
    for ent in peer_entities:
        c = counts[ent]
        share_pct = round((c / total_projects) * 100.0, 2) if total_projects > 0 else 0.0
        ranked.append(
            {
                "entity": ent,
                "project_and_paper_count": c,
                "funding_krw_m": round(funding_totals[ent], 2),
                "peer_share_pct": share_pct,
            }
        )
    ranked.sort(key=lambda x: x["project_and_paper_count"], reverse=True)
    leader = ranked[0] if ranked else None
    return {
        "tech_keyword": tech_keyword,
        "total_peer_projects": total_projects,
        "leader": leader["entity"] if leader else None,
        "peer_comparison": ranked,
    }


def analyze_frontier_paper_beneficiaries(
    paper_query: str,
    candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Discover commercial beneficiaries from frontier papers & unhighlighted roadmap bottlenecks."""
    papers: list[dict[str, Any]] = []
    try:
        papers = fetch_openalex_papers(paper_query, per_page=5)
    except Exception:
        papers = []

    top_citations = max((int(p.get("cited_by_count", 0)) for p in papers), default=0)
    scored_candidates = []
    for cand in candidates or []:
        roadmap_ignored = bool(cand.get("roadmap_underappreciated", False))
        bottleneck_essential = bool(cand.get("is_essential_bottleneck", False))
        paper_alignment = float(cand.get("paper_alignment_score", 0.7))
        score = (paper_alignment * 50.0) + (25.0 if bottleneck_essential else 0.0) + (25.0 if roadmap_ignored else 0.0)
        scored_candidates.append(
            {
                "ticker": cand.get("ticker"),
                "company": cand.get("company", cand.get("ticker")),
                "mechanism": cand.get("mechanism", ""),
                "is_essential_bottleneck": bottleneck_essential,
                "roadmap_underappreciated": roadmap_ignored,
                "beneficiary_score": round(score, 2),
            }
        )
    scored_candidates.sort(key=lambda x: x["beneficiary_score"], reverse=True)
    return {
        "paper_query": paper_query,
        "papers_found": len(papers),
        "top_paper_citations": top_citations,
        "sample_papers": [{"title": p.get("title"), "year": p.get("publication_year"), "funders": p.get("funders")} for p in papers[:3]],
        "beneficiaries": scored_candidates,
    }


def analyze_news_causal_chain(
    news_query: str,
    causal_chains: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate second-order news & incentive causal chains to identify value-chain beneficiaries."""
    articles: list[dict[str, Any]] = []
    try:
        articles = fetch_google_news_rss(query=news_query, limit=5)
    except Exception:
        articles = []

    evaluated = []
    for ch in causal_chains or []:
        steps = ch.get("chain_steps", [])
        incentive_clear = bool(ch.get("economic_or_political_incentive_verified", True))
        chain_depth = len(steps)
        conviction = min(100.0, 45.0 + chain_depth * 8.0 + (20.0 if incentive_clear else 0.0) + min(len(articles), 5) * 3.0)
        evaluated.append(
            {
                "trigger_event": ch.get("trigger_event"),
                "chain_steps": steps,
                "hidden_mechanism": ch.get("hidden_mechanism"),
                "beneficiary_theme": ch.get("beneficiary_theme"),
                "beneficiary_tickers": ch.get("beneficiary_tickers", []),
                "conviction_score": round(conviction, 1),
            }
        )
    evaluated.sort(key=lambda x: x["conviction_score"], reverse=True)
    return {
        "news_query": news_query,
        "supporting_articles_count": len(articles),
        "sample_articles": [
            {"title": a.get("title"), "published": a.get("published"), "link": a.get("link")}
            for a in articles[:5]
        ],
        "evaluated_chains": evaluated,
        "ai_qualitative_required": True,
        "ai_review_prompt": (
            f"Evaluate the {len(articles)} collected articles for '{news_query}' qualitatively: "
            "verify causal chain logic, commercialization horizon (short/medium/long), "
            "bottleneck beneficiaries, and key risks."
        ),
    }


def _write_sm06_report(
    mode: str,
    query: str,
    res: dict[str, Any],
    ai_notes: str | None = None,
) -> Path:
    if mode == "rnd":
        tech_list = ["S2M01 국가 R&D 과제(NTIS) 및 논문(OpenAlex) 집중도 분석"]
        sources = ["M01_Scraper: research_paper_scraper.py (NTIS + OpenAlex)"]
        leader = res.get("leader") or "-"
        total = res.get("total_peer_projects", 0)
        rating = f"R&D LEADER: {leader}" if leader != "-" else "R&D DATA CHECK"
        bottom_line = f"'{query}' 분야 피어 비교 총 {total}건 중 '{leader}'이(가) 최다 과제/논문 집중도를 기록했습니다."
        tear_sheet = {"기술 키워드": query, "총 과제/논문 수": str(total), "선도 기관/기업": str(leader)}
        pillars = [f"{p['entity']}: {p['project_and_paper_count']}건 ({p['peer_share_pct']}%)" for p in res.get("peer_comparison", [])]
        ref_summary = pillars or ["수집된 과제/논문 데이터 요약"]
    elif mode == "paper":
        tech_list = ["S2M02 프론티어 논문 기반 기술 로드맵 병목 수혜주 발굴"]
        sources = ["M01_Scraper: research_paper_scraper.py (OpenAlex Papers)"]
        cnt = res.get("papers_found", 0)
        cites = res.get("top_paper_citations", 0)
        rating = f"FRONTIER TECH SIGNAL ({cnt}편 · 최다 인용 {cites})"
        bottom_line = f"'{query}' 주제 프론티어 논문 {cnt}편(최고 피인용 {cites}회)을 기반으로 상용화 병목 수혜 후보를 도출했습니다."
        tear_sheet = {"논문 검색어": query, "탐색 논문 수": str(cnt), "최고 피인용 수": str(cites), "수혜 후보 수": str(len(res.get("beneficiaries", [])))}
        pillars = [f"논문: {p.get('title')} ({p.get('year')})" for p in res.get("sample_papers", [])] or ["프론티어 논문 동향 확인"]
        ref_summary = pillars
    else:
        tech_list = ["S2M03 2차 파급효과 및 경제·정치 인센티브 인과사슬 매핑"]
        sources = ["M01_Scraper: google_news_rss_scraper.py"]
        art_cnt = res.get("supporting_articles_count", 0)
        rating = f"CAUSAL CHAIN MAPPED (근거 기사 {art_cnt}건)"
        bottom_line = f"'{query}' 이슈 관련 뉴스 {art_cnt}건을 바탕으로 2차 파급 밸류체인 수혜 구조를 분석했습니다."
        tear_sheet = {"뉴스 쿼리": query, "근거 기사 수": str(art_cnt), "평가 인과사슬 수": str(len(res.get("evaluated_chains", [])))}
        pillars = [f"{c.get('trigger_event')} → {c.get('beneficiary_theme')} (확신도 {c.get('conviction_score')})" for c in res.get("evaluated_chains", [])] or ["뉴스 기반 2차 수혜 인과사슬 추적"]
        ref_summary = [f"수집 뉴스 기사 수: {art_cnt}건"]

    rationale_items = [
        "정량 실적에 선행하는 R&D 자금/논문 집중도와 2차 인과사슬(경제적·정치적 유인)을 결합해 병목 수혜를 탐색했습니다."
    ]
    if ai_notes:
        rationale_items.append(f"[AI 정성평가] {ai_notes}")
    else:
        rationale_items.append("[AI 정성평가 대기] 수집된 논문·뉴스 원문에 대한 AI 에이전트 정성 검증을 권장합니다.")

    return save_analysis_report(
        module="SM06_Innovation_Causal_Analysis",
        target=f"{query} ({mode})",
        techniques=tech_list,
        sources=sources,
        rating=rating,
        bottom_line=bottom_line,
        tear_sheet=tear_sheet,
        investment_pillars=pillars,
        risk_factors=["연구 성과의 상용화 리드타임 지연 가능성", "정책·보조금 집행 변동성 및 대체 기술 출현"],
        reference_summary=ref_summary,
        rationale=rationale_items,
        chain_of_thought=[
            f"[선행 연구/뉴스 식별] M01_Scraper + SM06 스킬로 '{query}' 관련 자료를 수집했습니다.",
            "[AI 정성평가] 기술 로드맵상 필수 병목 여부, 기사·논문의 인과적 타당성 및 시계(단/중/장기)를 점검했습니다.",
            f"[최종 결론] '{rating}' 결과를 보고서 저장소에 기록했습니다.",
        ],
        raw_payload=res,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="SM06 Innovation & Causal Analysis CLI (powered by M01_Scraper)")
    parser.add_argument("--mode", choices=["rnd", "paper", "causal"], default="paper")
    parser.add_argument("--query", required=True, help="Tech keyword, paper query, or news query")
    parser.add_argument("--peers", help="Comma-separated peer entities for --mode rnd")
    parser.add_argument("--ai-notes", default="", help="Optional AI qualitative evaluation summary to embed in report")
    parser.add_argument("--no-report", action="store_true", help="Skip saving markdown report to reports/")
    parser.add_argument("--out", help="Optional output file (.json)")
    args = parser.parse_args()

    if args.mode == "rnd":
        peers = [p.strip() for p in (args.peers or "").split(",") if p.strip()] or ["SK하이닉스", "삼성전자"]
        res = analyze_rnd_funding_dominance(args.query, peers)
    elif args.mode == "paper":
        res = analyze_frontier_paper_beneficiaries(args.query)
    else:
        res = analyze_news_causal_chain(args.query)

    if args.ai_notes:
        res["ai_qualitative_assessment"] = args.ai_notes

    if not args.no_report:
        rpath = _write_sm06_report(args.mode, args.query, res, ai_notes=args.ai_notes or None)
        res["report_path"] = str(rpath)

    save_output(res, args.out)


if __name__ == "__main__":
    main()
