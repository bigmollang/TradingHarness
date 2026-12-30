"""SM01_Geographic Local Web Server & REST API.

Serves the interactive World Map & Corporate Hierarchy Visual Composer UI,
provides JSON read/write endpoints synced with data/world_data.json,
live news + thumbnail aggregation, and global country metadata lookup.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from global_profiles import build_trade_and_companies
from sm01_geo import GeoStore

_M01_ROOT = Path(__file__).resolve().parent.parent.parent / "M01_Scraper"
if _M01_ROOT.is_dir() and str(_M01_ROOT) not in sys.path:
    sys.path.insert(0, str(_M01_ROOT))

from scrapers.google_news_rss_scraper import (  # noqa: E402
    fetch_news_with_thumbnails as _m01_fetch_news,
    translate_to_korean as _translate_to_korean,
)

if getattr(sys, "frozen", False):
    ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    _EXE_DIR = Path(sys.executable).resolve().parent
    _EXT_WB = _EXE_DIR / "data" / "world_bank_all.json"
    WB_DATA_PATH = _EXT_WB if _EXT_WB.exists() else ROOT_DIR / "data" / "world_bank_all.json"
else:
    ROOT_DIR = Path(__file__).resolve().parent
    WB_DATA_PATH = ROOT_DIR / "data" / "world_bank_all.json"
WEB_DIR = ROOT_DIR / "web"
STORE = GeoStore()

_WB_BY_ISO2: dict[str, dict[str, Any]] = {}
_WB_BY_NAME: dict[str, dict[str, Any]] = {}
if WB_DATA_PATH.exists():
    _WB_BY_ISO2 = json.loads(WB_DATA_PATH.read_text(encoding="utf-8"))
    for _item in _WB_BY_ISO2.values():
        _WB_BY_NAME[_item["name_en"].lower()] = _item

_NEWS_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}
_COUNTRY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 600


def fetch_news_with_thumbnails(
    query: str, mode: str = "country", iso: str = "", limit: int = 4
) -> list[dict[str, str]]:
    """Cached wrapper over M01_Scraper's news-with-thumbnails fetcher."""
    iso_up = iso.strip().upper()
    cache_key = f"{mode}:{iso_up}:{query}:{limit}"
    now = time.time()
    if cache_key in _NEWS_CACHE:
        ts, cached = _NEWS_CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return cached
    items = _m01_fetch_news(query=query, mode=mode, iso=iso_up, limit=limit)
    _NEWS_CACHE[cache_key] = (now, items)
    return items


_WB_ALIASES = {
    "united states of america": "US",
    "vietnam": "VN",
    "russia": "RU",
    "south korea": "KR",
    "north korea": "KP",
    "iran": "IR",
    "egypt": "EG",
    "turkey": "TR",
    "türkiye": "TR",
    "venezuela": "VE",
    "syria": "SY",
    "laos": "LA",
    "brunei": "BN",
    "ivory coast": "CI",
    "côte d'ivoire": "CI",
    "dem. rep. congo": "CD",
    "democratic republic of the congo": "CD",
    "congo": "CG",
    "tanzania": "TZ",
    "bolivia": "BO",
    "czechia": "CZ",
    "czech republic": "CZ",
    "slovakia": "SK",
    "taiwan": "TW",
    "united kingdom": "GB",
    "netherlands": "NL",
    "switzerland": "CH",
}


def _find_wb_entry(name: str, iso_a2: str = "") -> dict[str, Any] | None:
    if iso_a2 and iso_a2.upper() in _WB_BY_ISO2:
        return _WB_BY_ISO2[iso_a2.upper()]
    low = name.strip().lower()
    if low in _WB_ALIASES and _WB_ALIASES[low] in _WB_BY_ISO2:
        return _WB_BY_ISO2[_WB_ALIASES[low]]
    if low in _WB_BY_NAME:
        return _WB_BY_NAME[low]
    for wb_name, entry in _WB_BY_NAME.items():
        if low and (low in wb_name or wb_name.startswith(low)):
            return entry
    return None


_CURATED_GLOBAL_RELATIONS: dict[str, list[dict[str, Any]]] = {
    "CA": [
        {"target_iso": "US", "type": "ally", "summary": "USMCA 및 북미 안보 동맹 (NORAD/NATO)", "major": False},
        {"target_iso": "GB", "type": "ally", "summary": "영연방 및 파이브아이즈 동맹", "major": False},
        {"target_iso": "CN", "type": "partner", "summary": "원자재·농산물 주요 교역국", "major": False},
    ],
    "MX": [
        {"target_iso": "US", "type": "partner", "summary": "USMCA 최대 교역 및 니어쇼어링 제조 허브", "major": False},
        {"target_iso": "CN", "type": "partner", "summary": "대미 우회 제조·부품 공급망 연관", "major": False},
    ],
    "BR": [
        {"target_iso": "CN", "type": "partner", "summary": "최대 수출국 (대두·철광석·원유) 및 BRICS 파트너", "major": False},
        {"target_iso": "US", "type": "partner", "summary": "미주 핵심 교역·에너지 파트너", "major": False},
        {"target_iso": "IN", "type": "partner", "summary": "BRICS 남반구 경제 협력", "major": False},
    ],
    "AU": [
        {"target_iso": "US", "type": "ally", "summary": "AUKUS 안보 동맹 및 핵심 광물 파트너", "major": False},
        {"target_iso": "GB", "type": "ally", "summary": "AUKUS 및 영연방 동맹", "major": False},
        {"target_iso": "CN", "type": "partner", "summary": "철광석·LNG·리튬 최대 수출 시장", "major": False},
        {"target_iso": "JP", "type": "ally", "summary": "에너지·자원 안보 및 쿼드(QUAD) 파트너", "major": False},
    ],
    "RU": [
        {"target_iso": "CN", "type": "partner", "summary": "에너지·원자재 전략적 동반자", "major": False},
        {"target_iso": "IN", "type": "partner", "summary": "원유·방산 주요 교역국", "major": False},
        {"target_iso": "US", "type": "rival", "summary": "지정학적 대립 및 서방 경제제재", "major": False},
        {"target_iso": "UA", "type": "rival", "summary": "무력 충돌 및 영토 갈등", "major": False},
    ],
    "UA": [
        {"target_iso": "US", "type": "ally", "summary": "군사·재정 지원 핵심 파트너", "major": False},
        {"target_iso": "DE", "type": "ally", "summary": "유럽 방산·재건 지원 파트너", "major": False},
        {"target_iso": "PL", "type": "ally", "summary": "인접국 물류·군사 지원 허브", "major": False},
        {"target_iso": "RU", "type": "rival", "summary": "무력 충돌 및 안보 위협", "major": False},
    ],
    "PL": [
        {"target_iso": "US", "type": "ally", "summary": "NATO 동부전선 핵심 안보 동맹", "major": False},
        {"target_iso": "DE", "type": "ally", "summary": "EU 최대 교역·제조 공급망 파트너", "major": False},
        {"target_iso": "KR", "type": "partner", "summary": "K9·K2·FA-50 대규모 방산 협력 파트너", "major": False},
    ],
    "VN": [
        {"target_iso": "US", "type": "partner", "summary": "China+1 전자·의류 제조 수출 시장", "major": False},
        {"target_iso": "KR", "type": "partner", "summary": "최대 외국인 직접투자국(삼성 등) 및 생산기지", "major": False},
        {"target_iso": "CN", "type": "partner", "summary": "인접국 중간재 공급망 및 남중국해 긴장 병존", "major": False},
    ],
    "IR": [
        {"target_iso": "US", "type": "rival", "summary": "핵·제재 및 중동 패권 갈등", "major": False},
        {"target_iso": "IL", "type": "rival", "summary": "중동 군사·안보 적대 관계", "major": False},
        {"target_iso": "CN", "type": "partner", "summary": "제재 속 원유 수출 및 외교 협력", "major": False},
    ],
    "IL": [
        {"target_iso": "US", "type": "ally", "summary": "중동 핵심 안보·첨단기술 동맹", "major": False},
        {"target_iso": "IR", "type": "rival", "summary": "중동 군사·안보 대립", "major": False},
    ],
    "TR": [
        {"target_iso": "DE", "type": "partner", "summary": "EU 최대 교역 파트너", "major": False},
        {"target_iso": "US", "type": "ally", "summary": "NATO 동맹 (지정학적 독자노선 병존)", "major": False},
        {"target_iso": "RU", "type": "partner", "summary": "에너지·흑해 지정학 실리 협력", "major": False},
    ],
}


def _build_global_relations(iso2: str, region: str) -> list[dict[str, Any]]:
    if iso2 in _CURATED_GLOBAL_RELATIONS:
        return list(_CURATED_GLOBAL_RELATIONS[iso2])

    reg = region.lower()
    rels: list[dict[str, Any]] = []
    if "europe" in reg:
        rels = [
            {"target_iso": "DE", "type": "partner", "summary": "유럽 역내 핵심 경제·산업 파트너", "major": False},
            {"target_iso": "FR", "type": "partner", "summary": "유럽 역내 정치·경제 파트너", "major": False},
            {"target_iso": "US", "type": "ally", "summary": "대서양 안보·통상 파트너", "major": False},
        ]
    elif "east asia" in reg or "pacific" in reg:
        rels = [
            {"target_iso": "US", "type": "partner", "summary": "태평양 안보·수출 시장 파트너", "major": False},
            {"target_iso": "CN", "type": "partner", "summary": "역내 최대 교역·공급망 파트너", "major": False},
            {"target_iso": "JP", "type": "partner", "summary": "역내 자본·기술·교역 파트너", "major": False},
        ]
    elif "latin america" in reg:
        rels = [
            {"target_iso": "US", "type": "partner", "summary": "미주 최대 교역·금융 파트너", "major": False},
            {"target_iso": "CN", "type": "partner", "summary": "원자재·인프라 주요 협력국", "major": False},
        ]
    elif "middle east" in reg or "north africa" in reg:
        rels = [
            {"target_iso": "SA", "type": "partner", "summary": "역내 에너지·외교 중심국", "major": False},
            {"target_iso": "US", "type": "partner", "summary": "안보·에너지 파트너", "major": False},
            {"target_iso": "CN", "type": "partner", "summary": "원유·인프라 교역 파트너", "major": False},
        ]
    elif "south asia" in reg:
        rels = [
            {"target_iso": "IN", "type": "partner", "summary": "남아시아 역내 중심국", "major": False},
            {"target_iso": "US", "type": "partner", "summary": "수출·개발 파트너", "major": False},
            {"target_iso": "CN", "type": "partner", "summary": "인프라·교역 파트너", "major": False},
        ]
    else:
        rels = [
            {"target_iso": "CN", "type": "partner", "summary": "원자재·인프라 주요 교역 파트너", "major": False},
            {"target_iso": "US", "type": "partner", "summary": "글로벌 통상·개발 파트너", "major": False},
            {"target_iso": "FR", "type": "partner", "summary": "유럽 교역·외교 파트너", "major": False},
        ]
    return [r for r in rels if r["target_iso"] != iso2]


def lookup_global_country(name: str, iso_num: str = "", iso_a2: str = "", lat: float = 0.0, lng: float = 0.0) -> dict[str, Any]:
    """Build a rich country profile for any world country from World Bank global dataset."""
    cache_key = f"{iso_a2}:{iso_num}:{name}".lower()
    now = time.time()
    if cache_key in _COUNTRY_CACHE:
        ts, cached = _COUNTRY_CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS * 6:
            return cached

    wb = _find_wb_entry(name, iso_a2)
    if wb:
        c_iso2 = wb["iso_a2"]
        c_iso3 = wb["iso_a3"]
        name_en = wb["name_en"]
        name_ko = wb["name_ko"]
        region = wb["region"]
        coords = wb["coordinates"] if (wb["coordinates"][0] or wb["coordinates"][1]) else [lat, lng]
        gdp_t = wb["gdp_usd_trillion"]
        gdp_pc = wb["gdp_per_capita_usd"]
        growth = wb["gdp_growth_pct"]
        pop_m = wb["population_million"]
        rd_pct = wb["rd_pct_of_gdp"]
        tech_score = wb["tech_level_score"]
        stability = wb["political_stability_score"]
        capital = wb["capital"]
        income_tier = wb["income_level"]
    else:
        c_iso2 = (iso_a2 or (name[:2] if name else "XX")).upper()
        c_iso3 = (name[:3] if name else "XXX").upper()
        name_en = name or "Unknown"
        name_ko = _translate_to_korean(name_en)
        region = "Global"
        coords = [lat, lng]
        gdp_t = 0.0
        gdp_pc = 0
        growth = 0.0
        pop_m = 0.0
        rd_pct = 0.0
        tech_score = 50
        stability = 55
        capital = "-"
        income_tier = "World Bank 데이터 미제공 지역"

    industry_trade, companies = build_trade_and_companies(
        c_iso2, name_ko, name_en, region, income_tier
    )

    profile = {
        "iso_a2": c_iso2,
        "iso_a3": c_iso3,
        "name_ko": name_ko,
        "name_en": name_en,
        "region": region,
        "coordinates": [round(float(coords[0]), 2), round(float(coords[1]), 2)],
        "_ephemeral": True,
        "economy": {
            "gdp_usd_trillion": gdp_t,
            "gdp_per_capita_usd": gdp_pc,
            "gdp_growth_pct": growth,
            "currency": "Local",
            "market_index": f"{c_iso2} Market",
            "economic_tier": f"{income_tier} · Capital: {capital}",
        },
        "science_tech": {
            "tech_level_score": tech_score,
            "rd_pct_of_gdp": rd_pct,
            "key_tech_domains": ["World Bank R&D·소득수준 기반 지표"],
            "innovation_summary": f"World Bank 공식 통계 기반 (R&D 비중 {rd_pct}%). '이 국가 저장' 후 핵심 기술·기업을 추가할 수 있습니다.",
        },
        "demographics": {
            "population_million": pop_m,
            "median_age": 32.0,
            "labor_trend": "World Bank 최신 인구 통계 연동",
        },
        "politics": {
            "leader_name": f"수도: {capital}",
            "leader_title": "Government",
            "leader_inclination": "편집을 통해 지도자 성향 및 정책 기조를 입력하세요.",
            "political_stability_score": stability,
            "policy_summary": "",
        },
        "geopolitics": {
            "neighbors": [],
            "relations": _build_global_relations(c_iso2, region),
        },
        "industry_trade": industry_trade,
        "analysis_knowhow": {
            "value_chain_role": f"{income_tier} · Global Market Participant",
            "macro_sensitivity": {
                "interest_rate": "medium",
                "fx_usd": "medium",
                "energy_commodity": "medium",
                "geopolitical_tariff": "medium",
            },
            "structural_tailwinds": [],
            "key_risks": [],
            "m01_scraper_refs": {"worldbank_iso": c_iso3},
        },
        "companies": companies,
    }
    _COUNTRY_CACHE[cache_key] = (now, profile)
    return profile


class GeoHandler(BaseHTTPRequestHandler):
    """HTTP request handler for static UI assets and JSON API."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        print(f"[SM01_Geo] {self.address_string()} - {format % args}")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        mime_type, _ = mimetypes.guess_type(str(file_path))
        content = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({"status": "ok", "service": "SM01_Geographic"})
            return
        if path == "/api/data":
            self._send_json(STORE.load())
            return
        if path == "/api/world-summary":
            self._send_json(_WB_BY_ISO2)
            return
        if path == "/api/tickers":
            self._send_json(STORE.export_m01_scraper_targets())
            return
        if path == "/api/news":
            query = (qs.get("q", [""])[0]).strip()
            mode = (qs.get("mode", ["country"])[0]).strip()
            iso = (qs.get("iso", [""])[0]).strip()
            limit = int(qs.get("limit", ["4"])[0])
            if not query:
                self._send_json({"items": []})
                return
            items = fetch_news_with_thumbnails(query, mode=mode, iso=iso, limit=min(limit, 8))
            self._send_json({"query": query, "mode": mode, "iso": iso, "items": items})
            return
        if path == "/api/country-lookup":
            name = qs.get("name", [""])[0]
            iso_num = qs.get("iso", [""])[0]
            iso_a2 = qs.get("iso_a2", [""])[0]
            lat = float(qs.get("lat", ["0"])[0])
            lng = float(qs.get("lng", ["0"])[0])
            profile = lookup_global_country(name=name, iso_num=iso_num, iso_a2=iso_a2, lat=lat, lng=lng)
            self._send_json(profile)
            return

        rel_path = "index.html" if path in ("/", "") else path.lstrip("/")
        target = (WEB_DIR / rel_path).resolve()
        if not str(target).startswith(str(WEB_DIR.resolve())):
            self.send_error(HTTPStatus.FORBIDDEN, "Access denied")
            return
        self._send_file(target)

    def do_PUT(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/api/data":
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json({"error": f"Invalid JSON: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if not isinstance(payload, dict) or not isinstance(payload.get("countries"), list):
            self._send_json(
                {"error": "Payload must be an object with a 'countries' array."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        STORE.save(payload)
        self._send_json({"status": "saved", "updated_at": payload.get("updated_at")})


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM01_Geographic visual application server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8501, help="Bind port (default: 8501)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), GeoHandler)
    print(f"SM01_Geographic Visual App running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SM01_Geographic server.")
        server.server_close()


if __name__ == "__main__":
    main()
