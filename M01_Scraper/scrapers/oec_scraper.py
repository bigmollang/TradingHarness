"""OEC (Observatory of Economic Complexity) v2 Tesseract API scraper.

Official Docs: https://oec.world/en/resources/documentation
Endpoint: https://api-v2.oec.world/tesseract/data.jsonrecords
Auth: None required for public trade & ECI cubes (optional OEC_API_TOKEN for pro cubes).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, save_output

OEC_BASE_URL = "https://api-v2.oec.world/tesseract"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
}


def list_cubes(keyword: str | None = None) -> list[dict[str, Any]]:
    """List available OEC Tesseract cubes, optionally filtered by keyword."""
    payload = http_get_json(f"{OEC_BASE_URL}/cubes", headers=DEFAULT_HEADERS, timeout=20)
    cubes = payload.get("cubes", [])
    kw = (keyword or "").strip().lower()
    rows: list[dict[str, Any]] = []
    for cube in cubes:
        name = cube.get("name", "")
        ann = cube.get("annotations") or {}
        caption = cube.get("caption") or ann.get("dataset_name") or ""
        if kw and kw not in name.lower() and kw not in caption.lower():
            continue
        rows.append(
            {
                "name": name,
                "caption": caption,
                "source": ann.get("source_name", ""),
                "topic": ann.get("topic", ""),
            }
        )
    return rows


def query_oec_cube(
    cube: str,
    drilldowns: str,
    measures: str,
    include: str | None = None,
    sort: str | None = None,
    limit: int = 50,
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Query an OEC Tesseract cube via data.jsonrecords and return record rows."""
    params: dict[str, Any] = {
        "cube": cube,
        "drilldowns": drilldowns,
        "measures": measures,
        "limit": limit,
    }
    if include:
        params["include"] = include
    if sort:
        params["sort"] = sort
    if token:
        params["token"] = token

    payload = http_get_json(
        f"{OEC_BASE_URL}/data.jsonrecords",
        params=params,
        headers=DEFAULT_HEADERS,
        timeout=30,
    )
    return payload.get("data", [])


def fetch_trade(
    country: str,
    year: int = 2023,
    direction: str = "export",
    drilldowns: str | None = None,
    limit: int = 50,
    cube: str = "trade_i_baci_a_22",
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch country trade breakdown (by HS4 product or partner) from OEC BACI cube."""
    country_dim = "Exporter Country" if direction == "export" else "Importer Country"
    default_dd = f"HS4,{country_dim},Year"
    include = f"{country_dim}:{country};Year:{year}"
    return query_oec_cube(
        cube=cube,
        drilldowns=drilldowns or default_dd,
        measures="Trade Value",
        include=include,
        sort="Trade Value.desc",
        limit=limit,
        token=token,
    )


def fetch_eci(
    year: int = 2023,
    country: str | None = None,
    limit: int = 100,
    cube: str = "complexity_eci_a_hs22_hs4",
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch Economic Complexity Index (ECI) rankings by country and year."""
    include = f"Year:{year}"
    if country:
        include = f"{include};Country:{country}"
    return query_oec_cube(
        cube=cube,
        drilldowns="Country,Year",
        measures="ECI",
        include=include,
        sort="ECI.desc",
        limit=limit,
        token=token,
    )


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="OEC (Observatory of Economic Complexity) v2 API scraper")
    parser.add_argument("--token", default=os.environ.get("OEC_API_TOKEN", ""), help="Optional OEC Pro API token")

    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_cubes = sub.add_parser("cubes", parents=[out_parent], help="List available OEC data cubes")
    p_cubes.add_argument("--keyword", help="Filter cubes by keyword (e.g. baci, eci, tariff)")

    p_trade = sub.add_parser("trade", parents=[out_parent], help="Query country exports/imports by product")
    p_trade.add_argument("--country", default="askor", help="OEC country ID (e.g. askor, nausa, aschn)")
    p_trade.add_argument("--year", type=int, default=2023, help="Year (e.g. 2023, 2024)")
    p_trade.add_argument("--direction", choices=["export", "import"], default="export")
    p_trade.add_argument("--drilldowns", help="Custom drilldowns (default: HS4,<Exporter|Importer> Country,Year)")
    p_trade.add_argument("--cube", default="trade_i_baci_a_22")
    p_trade.add_argument("--limit", type=int, default=50)

    p_eci = sub.add_parser("eci", parents=[out_parent], help="Query Economic Complexity Index (ECI) rankings")
    p_eci.add_argument("--year", type=int, default=2023)
    p_eci.add_argument("--country", help="Optional OEC country ID filter (e.g. askor)")
    p_eci.add_argument("--cube", default="complexity_eci_a_hs22_hs4")
    p_eci.add_argument("--limit", type=int, default=100)

    p_raw = sub.add_parser("query", parents=[out_parent], help="Run a custom OEC cube query")
    p_raw.add_argument("--cube", required=True)
    p_raw.add_argument("--drilldowns", required=True)
    p_raw.add_argument("--measures", required=True)
    p_raw.add_argument("--include")
    p_raw.add_argument("--sort")
    p_raw.add_argument("--limit", type=int, default=50)

    args = parser.parse_args()
    token = args.token.strip() or None

    if args.command == "cubes":
        rows = list_cubes(args.keyword)
    elif args.command == "trade":
        rows = fetch_trade(
            country=args.country,
            year=args.year,
            direction=args.direction,
            drilldowns=args.drilldowns,
            limit=args.limit,
            cube=args.cube,
            token=token,
        )
    elif args.command == "eci":
        rows = fetch_eci(
            year=args.year,
            country=args.country,
            limit=args.limit,
            cube=args.cube,
            token=token,
        )
    else:
        rows = query_oec_cube(
            cube=args.cube,
            drilldowns=args.drilldowns,
            measures=args.measures,
            include=args.include,
            sort=args.sort,
            limit=args.limit,
            token=token,
        )

    save_output(rows, args.out)


if __name__ == "__main__":
    main()
