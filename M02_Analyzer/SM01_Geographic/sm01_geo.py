"""SM01_Geographic: Agent-optimized Geographic & Corporate Hierarchy Query Engine.

Provides deterministic access to country macro/geopolitical profiles,
corporate hierarchies, proven industry analysis frameworks (Porter's 5 Forces,
Economic Moat, Value Chain, Macro Sensitivity), and M01_Scraper references.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import sys

def _resolve_default_data_path() -> Path:
    if getattr(sys, "frozen", False):
        exe_data = Path(sys.executable).resolve().parent / "data" / "world_data.json"
        if exe_data.exists():
            return exe_data
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "data" / "world_data.json"
    return Path(__file__).resolve().parent / "data" / "world_data.json"

DEFAULT_DATA_PATH = _resolve_default_data_path()


@dataclass
class GeoStore:
    """In-memory interface to the SM01_Geographic knowledge base."""

    data_path: Path = DEFAULT_DATA_PATH

    def load(self) -> dict[str, Any]:
        """Load the full world_data.json payload."""
        with self.data_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def save(self, payload: dict[str, Any]) -> None:
        """Persist updated payload with an updated ISO-8601 timestamp."""
        payload["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with self.data_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def list_countries(self) -> list[dict[str, Any]]:
        """Return all countries in the store."""
        return self.load().get("countries", [])

    def get_country(self, iso_a2: str) -> dict[str, Any] | None:
        """Find a country by ISO-3166-1 alpha-2 code (case-insensitive)."""
        target = iso_a2.strip().upper()
        for country in self.list_countries():
            if country.get("iso_a2", "").upper() == target:
                return country
        return None

    def list_companies(self, iso_a2: str | None = None, sector: str | None = None) -> list[dict[str, Any]]:
        """List companies, optionally filtered by country ISO-A2 and/or sector."""
        results: list[dict[str, Any]] = []
        target_iso = iso_a2.strip().upper() if iso_a2 else None
        target_sector = sector.strip().lower() if sector else None

        for country in self.list_countries():
            if target_iso and country.get("iso_a2", "").upper() != target_iso:
                continue
            for comp in country.get("companies", []):
                if target_sector and target_sector not in comp.get("sector", "").lower():
                    continue
                enriched = dict(comp)
                enriched["_country_iso"] = country.get("iso_a2")
                enriched["_country_name_ko"] = country.get("name_ko")
                results.append(enriched)
        return results

    def get_company(self, identifier: str) -> dict[str, Any] | None:
        """Find a company by id, ticker, or name (exact/case-insensitive)."""
        key = identifier.strip().lower()
        for comp in self.list_companies():
            if (
                comp.get("id", "").lower() == key
                or comp.get("ticker", "").lower() == key
                or comp.get("tv_ticker", "").lower() == key
                or comp.get("name_en", "").lower() == key
                or comp.get("name_ko", "").lower() == key
            ):
                return comp
        return None

    def get_competitor_graph(self, company_id: str) -> dict[str, Any]:
        """Return a company's cross-border competitor links and macro context."""
        comp = self.get_company(company_id)
        if not comp:
            return {"error": f"Company '{company_id}' not found"}

        linked: list[dict[str, Any]] = []
        for c in comp.get("competitors", []):
            resolved = self.get_company(c["company_id"]) if c.get("company_id") else None
            linked.append({
                "name": c.get("name"),
                "country_iso": c.get("country_iso"),
                "note": c.get("note"),
                "resolved_ticker": resolved.get("ticker") if resolved else None,
                "resolved_moat": (
                    resolved.get("analysis_knowhow", {}).get("moat", {}).get("rating")
                    if resolved
                    else None
                ),
            })
        return {
            "company": comp.get("name_ko"),
            "ticker": comp.get("ticker"),
            "country": comp.get("_country_iso"),
            "sector": comp.get("sector"),
            "competitors": linked,
        }

    def export_m01_scraper_targets(self) -> dict[str, Any]:
        """Extract all M01_Scraper symbols (Yahoo, TradingView, KRX, OpenDART, Macro) for batch scraping."""
        tv_tickers: list[str] = []
        yahoo_symbols: list[str] = []
        krx_codes: list[str] = []
        macro_indices: list[str] = []
        fx_pairs: list[str] = []

        for country in self.list_countries():
            refs = country.get("analysis_knowhow", {}).get("m01_scraper_refs", {})
            if refs.get("tv_index"):
                macro_indices.append(refs["tv_index"])
            if refs.get("fx_pair"):
                fx_pairs.append(refs["fx_pair"])
            for comp in country.get("companies", []):
                crefs = comp.get("analysis_knowhow", {}).get("m01_scraper_refs", {})
                if crefs.get("tv_ticker"):
                    tv_tickers.append(crefs["tv_ticker"])
                if crefs.get("yahoo_symbol"):
                    yahoo_symbols.append(crefs["yahoo_symbol"])
                if crefs.get("krx_code"):
                    krx_codes.append(crefs["krx_code"])

        return {
            "tradingview_company_tickers": tv_tickers,
            "tradingview_macro_indices": macro_indices,
            "tradingview_fx_pairs": sorted(set(fx_pairs)),
            "yahoo_symbols": yahoo_symbols,
            "krx_codes": krx_codes,
        }

    def validate_competitors(self) -> dict[str, Any]:
        """Verify that every competitor reference resolves to a complete company record."""
        companies_by_id = {c["id"]: c for c in self.list_companies()}
        missing: list[dict[str, str]] = []
        total_links = 0
        for comp in companies_by_id.values():
            for ref in comp.get("competitors", []):
                total_links += 1
                cid = ref.get("company_id")
                if not cid or cid not in companies_by_id:
                    missing.append({
                        "source_company": comp["id"],
                        "competitor_name": ref.get("name", ""),
                        "company_id": str(cid),
                    })
        return {
            "total_competitor_links": total_links,
            "missing_count": len(missing),
            "missing": missing,
        }

    def summary(self) -> dict[str, Any]:
        """Return high-level counts and coverage stats for the agent."""
        countries = self.list_countries()
        companies = self.list_companies()
        sectors = sorted({c.get("sector", "Unknown") for c in companies})
        return {
            "country_count": len(countries),
            "company_count": len(companies),
            "sectors": sectors,
            "countries": [
                {
                    "iso_a2": c["iso_a2"],
                    "name_ko": c["name_ko"],
                    "gdp_usd_trillion": c["economy"]["gdp_usd_trillion"],
                    "tech_level_score": c["science_tech"]["tech_level_score"],
                    "political_stability_score": c["politics"]["political_stability_score"],
                    "company_count": len(c.get("companies", [])),
                }
                for c in countries
            ],
        }


M02_ROOT = Path(__file__).resolve().parent.parent
if str(M02_ROOT) not in sys.path:
    sys.path.insert(0, str(M02_ROOT))

def _write_sm01_report(cmd: str, result: dict[str, Any]) -> Path | None:
    if not isinstance(result, dict) or "error" in result:
        return None
    from reports.report_manager import save_analysis_report

    if cmd == "country":
        target = f"{result.get('name_ko')} ({result.get('iso_a2')})"
        econ = result.get("economy", {})
        tech = result.get("science_tech", {})
        pol = result.get("politics", {})
        kh = result.get("analysis_knowhow", {})
        rating = f"MACRO PROFILE (기술 {tech.get('tech_level_score')}/100 · 안정성 {pol.get('political_stability_score')}/100)"
        bottom_line = f"{target}는 {kh.get('value_chain_role')} 역할을 수행하며 GDP ${econ.get('gdp_usd_trillion')}T 규모의 시장입니다."
        tear = {
            "경제규모 (GDP / 성장률)": f"${econ.get('gdp_usd_trillion')}T ({econ.get('gdp_growth_pct')}%)",
            "과학기술 수준 (R&D%)": f"{tech.get('tech_level_score')}/100 (R&D {tech.get('rd_pct_of_gdp')}%)",
            "정치 안정성": f"{pol.get('political_stability_score')}/100",
            "등록 주요기업 수": f"{len(result.get('companies', []))}개",
        }
        pillars = kh.get("structural_tailwinds", []) or ["주요 산업 기반 수출 경쟁력"]
        risks = kh.get("key_risks", []) or ["거시/환율 변동성"]
        techs = ["지리적 거시·산업 프로파일링", "국가 밸류체인 역할 분석", "지정학·거시 민감도 매트릭스"]
        refs = [f"주요 수출품: {', '.join(result.get('industry_trade', {}).get('major_exports', []))}"]
        rat = [f"지도자 성향: {pol.get('leader_inclination')}", f"거시 민감도(환율): {kh.get('macro_sensitivity', {}).get('fx_usd')}"]
        cot = ["[국가 데이터 로드] SM01_Geographic에서 거시·정치·무역 프로파일을 로드했습니다.", "[구조적 평가] 산업·수출입 및 밸류체인 병목 위치를 점검했습니다."]
    elif cmd == "company":
        target = f"{result.get('name_ko')} ({result.get('ticker')})"
        kh = result.get("analysis_knowhow", {})
        moat = kh.get("moat", {})
        rating = f"{moat.get('rating', 'N/A')} MOAT ({result.get('sector')})"
        bottom_line = f"{target}은(는) {result.get('sector_rank_global')} 지위를 보유하며 {moat.get('summary', '')}"
        tear = {
            "글로벌 순위": str(result.get("sector_rank_global")),
            "경제적 해자": str(moat.get("rating")),
            "밸류체인 위치": str(kh.get("value_chain", {}).get("position")),
            "가격결정력": str(kh.get("financial_profile", {}).get("pricing_power")),
        }
        pillars = kh.get("catalysts_and_risks", {}).get("bull_catalysts", []) or ["핵심 제품 경쟁력"]
        risks = kh.get("catalysts_and_risks", {}).get("bear_risks", []) or ["경쟁 심화 리스크"]
        techs = ["기업 지리·밸류체인 프로파일링", "Porter's 5 Forces", "경쟁사 교차 매핑"]
        refs = [f"주요 제품: {', '.join(result.get('products', []))}"]
        rat = [f"해자 원천: {', '.join(moat.get('sources', []))}"]
        cot = ["[기업 프로파일 로드] SM01_Geographic에서 기업·경쟁사·해자 데이터를 로드했습니다.", "[경쟁구도 평가] 글로벌 경쟁사 및 밸류체인 의존도를 검토했습니다."]
    else:
        target = f"{result.get('company')} ({result.get('ticker')}) 경쟁 구도"
        rating = f"COMPETITOR GRAPH ({len(result.get('competitors', []))}개국/기업)"
        bottom_line = f"{target}의 글로벌 경쟁사 네트워크 분석 결과입니다."
        tear = {"분석 대상": target, "연결 경쟁사 수": f"{len(result.get('competitors', []))}개"}
        pillars = [f"{c.get('name')} ({c.get('country_iso')}): {c.get('note')}" for c in result.get("competitors", [])]
        risks = ["글로벌 경쟁사 간 기술·원가·점유율 경합"]
        techs = ["크로스보더 경쟁사 그래프 분석"]
        refs = pillars
        rat = ["경쟁사별 해자 등급 및 소속 국가 거시환경 교차 비교"]
        cot = ["[경쟁사 그래프 탐색] SM01_Geographic에서 타겟 기업의 경쟁사 링크를 추적했습니다."]

    return save_analysis_report(
        module="SM01_Geographic",
        target=target,
        techniques=techs,
        sources=["SM01_Geographic: world_data.json", "M01_Scraper: World Bank / TradingView Refs"],
        rating=rating,
        bottom_line=bottom_line,
        tear_sheet=tear,
        investment_pillars=pillars,
        risk_factors=risks,
        reference_summary=refs,
        rationale=rat,
        chain_of_thought=cot,
        raw_payload=result,
    )


def _main() -> None:
    parser = argparse.ArgumentParser(description="SM01_Geographic Agent Query CLI")
    parser.add_argument("--no-report", action="store_true", help="Skip saving markdown report")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("summary", help="Show dataset summary")
    p_country = sub.add_parser("country", help="Get country profile by ISO-A2")
    p_country.add_argument("iso_a2")

    p_comp = sub.add_parser("company", help="Get company profile by id, ticker, or name")
    p_comp.add_argument("identifier")

    p_competitors = sub.add_parser("competitors", help="Get cross-border competitor graph")
    p_competitors.add_argument("company_id")

    sub.add_parser("tickers", help="Export all M01_Scraper symbols")
    sub.add_parser("validate", help="Validate competitor links for zero missing data")

    args = parser.parse_args()
    store = GeoStore()

    if args.cmd == "summary":
        result = store.summary()
    elif args.cmd == "country":
        result = store.get_country(args.iso_a2) or {"error": "Country not found"}
    elif args.cmd == "company":
        result = store.get_company(args.identifier) or {"error": "Company not found"}
    elif args.cmd == "competitors":
        result = store.get_competitor_graph(args.company_id)
    elif args.cmd == "tickers":
        result = store.export_m01_scraper_targets()
    elif args.cmd == "validate":
        result = store.validate_competitors()
    else:
        result = {}

    if not args.no_report and args.cmd in ("country", "company", "competitors"):
        rpath = _write_sm01_report(args.cmd, result)
        if rpath and isinstance(result, dict):
            result["report_path"] = str(rpath)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _main()
