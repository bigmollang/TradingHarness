"""World Bank v2 & OECD SDMX REST API scraper (zero external dependencies).

World Bank Docs: https://datahelpdesk.worldbank.org/knowledgebase/topics/125589
OECD Docs: https://data.oecd.org/api/sdmx-json-documentation/
Auth: None required.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import urllib.parse
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, http_request, save_output

WORLD_BANK_URL = "https://api.worldbank.org/v2"
OECD_SDMX_URL = "https://sdmx.oecd.org/public/rest/data"


def fetch_worldbank_indicator(
    country: str,
    indicator: str,
    date_range: str | None = None,
    per_page: int = 1000,
) -> list[dict[str, Any]]:
    """Fetch indicator observations from World Bank v2 API."""
    url = f"{WORLD_BANK_URL}/country/{urllib.parse.quote(country, safe=';')}/indicator/{urllib.parse.quote(indicator)}"
    params: dict[str, Any] = {"format": "json", "per_page": per_page}
    if date_range:
        params["date"] = date_range

    payload = http_get_json(url, params=params, timeout=45)
    if isinstance(payload, list) and len(payload) >= 2 and isinstance(payload[1], list):
        rows: list[dict[str, Any]] = []
        for item in payload[1]:
            rows.append(
                {
                    "country_id": (item.get("country") or {}).get("id"),
                    "country": (item.get("country") or {}).get("value"),
                    "country_iso3": item.get("countryiso3code"),
                    "indicator_id": (item.get("indicator") or {}).get("id"),
                    "indicator": (item.get("indicator") or {}).get("value"),
                    "date": item.get("date"),
                    "value": item.get("value"),
                }
            )
        return rows
    if isinstance(payload, list) and payload and isinstance(payload[0], dict) and "message" in payload[0]:
        raise RuntimeError(f"World Bank API error: {payload[0]['message']}")
    return []


def fetch_oecd_data(
    dataflow: str,
    key: str = "all",
    start_period: str | None = None,
    end_period: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch OECD SDMX REST data in CSV-with-labels format and parse into dicts."""
    url = f"{OECD_SDMX_URL}/{dataflow}/{key}"
    params: dict[str, Any] = {"format": "csvfilewithlabels"}
    if start_period:
        params["startPeriod"] = start_period
    if end_period:
        params["endPeriod"] = end_period

    raw = http_request(
        url,
        method="GET",
        params=params,
        headers={"Accept": "text/csv, application/vnd.sdmx.data+csv;version=1.0.0"},
        timeout=30,
    )
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]


def fetch_worldbank_all_countries_snapshot() -> dict[str, dict[str, Any]]:
    """Fetch latest GDP, GDP/capita, growth, population, and R&D% for all World Bank countries."""
    from concurrent.futures import ThreadPoolExecutor

    meta_raw = http_get_json(f"{WORLD_BANK_URL}/country", params={"format": "json", "per_page": 350}, timeout=20)[1]
    countries_meta = [
        c for c in meta_raw
        if c.get("region", {}).get("id") != "NA" and c.get("iso2Code") and len(c["iso2Code"]) == 2
    ]

    indicators = {
        "gdp": "NY.GDP.MKTP.CD",
        "gdp_pc": "NY.GDP.PCAP.CD",
        "growth": "NY.GDP.MKTP.KD.ZG",
        "pop": "SP.POP.TOTL",
        "rd": "GB.XPD.RSDV.GD.ZS",
    }

    def _fetch_ind(ind_code: str) -> dict[str, float]:
        try:
            res = http_get_json(
                f"{WORLD_BANK_URL}/country/all/indicator/{ind_code}",
                params={"format": "json", "mrnev": 1, "per_page": 350},
                timeout=20,
            )
            if not isinstance(res, list) or len(res) < 2 or not res[1]:
                return {}
            return {
                r["countryiso3code"]: float(r["value"])
                for r in res[1]
                if r.get("countryiso3code") and r.get("value") is not None
            }
        except Exception:
            return {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        ind_results = dict(zip(indicators.keys(), pool.map(_fetch_ind, indicators.values())))

    by_iso2: dict[str, dict[str, Any]] = {}
    for c in countries_meta:
        iso2 = c["iso2Code"].upper()
        iso3 = c["id"].upper()
        gdp_usd = ind_results["gdp"].get(iso3, 0.0)
        rd_pct = round(ind_results["rd"].get(iso3, 0.0), 2)
        if rd_pct > 0:
            tech_score = round(min(99, max(30, 35 + rd_pct * 15)))
        else:
            inc = c.get("incomeLevel", {}).get("id", "LMC")
            tech_score = {"HIC": 75, "UMC": 58, "LMC": 45, "LIC": 32}.get(inc, 50)
        lat = float(c["latitude"]) if c.get("latitude") else 0.0
        lng = float(c["longitude"]) if c.get("longitude") else 0.0
        by_iso2[iso2] = {
            "iso_a2": iso2,
            "iso_a3": iso3,
            "name_en": c["name"],
            "region": c.get("region", {}).get("value", "Global").strip(),
            "income_level": c.get("incomeLevel", {}).get("value", "Unknown"),
            "capital": c.get("capitalCity") or "-",
            "coordinates": [round(lat, 2), round(lng, 2)],
            "gdp_usd_trillion": round(gdp_usd / 1e12, 3) if gdp_usd else 0.0,
            "gdp_per_capita_usd": round(ind_results["gdp_pc"].get(iso3, 0.0)),
            "gdp_growth_pct": round(ind_results["growth"].get(iso3, 0.0), 2),
            "population_million": round(ind_results["pop"].get(iso3, 0.0) / 1e6, 2),
            "rd_pct_of_gdp": rd_pct,
            "tech_level_score": tech_score,
            "political_stability_score": 55,
        }
    return by_iso2


def main() -> None:
    parser = argparse.ArgumentParser(description="World Bank v2 & OECD SDMX REST API scraper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_wb = subparsers.add_parser("worldbank", help="Query World Bank v2 indicator API")
    p_wb.add_argument("--country", default="KOR;USA;CHN", help="ISO2/ISO3 codes separated by ';' (or 'all')")
    p_wb.add_argument("--indicator", default="NY.GDP.MKTP.CD", help="Indicator code (e.g. NY.GDP.MKTP.CD)")
    p_wb.add_argument("--date", dest="date_range", help="Year or range (e.g. 2015:2024)")
    p_wb.add_argument("--per-page", type=int, default=1000)
    p_wb.add_argument("--out", help="Output file path (.csv or .json)")

    p_oecd = subparsers.add_parser("oecd", help="Query OECD SDMX REST API")
    p_oecd.add_argument("--dataflow", required=True, help="Dataflow ID (e.g. OECD.SDD.STES,DSD_KEI@DF_KEI,4.0)")
    p_oecd.add_argument("--key", default="all", help="SDMX dimension filter key (default: all)")
    p_oecd.add_argument("--start", dest="start_period", help="Start period (e.g. 2024-01)")
    p_oecd.add_argument("--end", dest="end_period", help="End period (e.g. 2025-12)")
    p_oecd.add_argument("--out", help="Output file path (.csv or .json)")

    p_snap = subparsers.add_parser("worldbank-snapshot", help="Fetch latest global country macro snapshot")
    p_snap.add_argument("--out", help="Output JSON path")

    args = parser.parse_args()
    if args.command == "worldbank":
        rows = fetch_worldbank_indicator(
            country=args.country,
            indicator=args.indicator,
            date_range=args.date_range,
            per_page=args.per_page,
        )
        save_output(rows, args.out)
    elif args.command == "worldbank-snapshot":
        snap = fetch_worldbank_all_countries_snapshot()
        save_output(snap, args.out)
    elif args.command == "oecd":
        rows = fetch_oecd_data(
            dataflow=args.dataflow,
            key=args.key,
            start_period=args.start_period,
            end_period=args.end_period,
        )
        save_output(rows, args.out)


if __name__ == "__main__":
    main()
