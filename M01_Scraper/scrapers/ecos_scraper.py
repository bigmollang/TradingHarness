"""Official Bank of Korea ECOS Open API scraper.

Official Docs: https://ecos.bok.or.kr/api/
Auth: ECOS_API_KEY (defaults to 'sample' for quick testing, max 10 rows per sample call)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, save_output

BASE_URL = "https://ecos.bok.or.kr/api"


def _extract_rows(data: dict[str, Any], service: str) -> list[dict[str, Any]]:
    if "RESULT" in data and service not in data:
        res = data["RESULT"]
        raise RuntimeError(f"ECOS API error [{res.get('CODE')}]: {res.get('MESSAGE')}")
    block = data.get(service)
    if not block:
        raise RuntimeError(f"Unexpected ECOS response format for {service}: {data}")
    res = block.get("RESULT")
    if res and res.get("CODE") not in (None, "INFO-000"):
        raise RuntimeError(f"ECOS API error [{res.get('CODE')}]: {res.get('MESSAGE')}")
    return block.get("row", [])


def fetch_tables(api_key: str, stat_code: str = "", start: int = 1, end: int = 100, lang: str = "kr") -> list[dict[str, Any]]:
    """List ECOS statistical tables via StatisticTableList."""
    url = f"{BASE_URL}/StatisticTableList/{api_key}/json/{lang}/{start}/{end}/"
    if stat_code:
        url = f"{url}{stat_code}/"
    return _extract_rows(http_get_json(url), "StatisticTableList")


def fetch_items(api_key: str, stat_code: str, start: int = 1, end: int = 100, lang: str = "kr") -> list[dict[str, Any]]:
    """List ECOS statistical item codes for a table via StatisticItemList."""
    url = f"{BASE_URL}/StatisticItemList/{api_key}/json/{lang}/{start}/{end}/{stat_code}/"
    return _extract_rows(http_get_json(url), "StatisticItemList")


def fetch_statistics(
    api_key: str,
    stat_code: str,
    cycle: str,
    start_date: str,
    end_date: str,
    item_code: str = "",
    start: int = 1,
    end: int = 100,
    lang: str = "kr",
) -> list[dict[str, Any]]:
    """Query ECOS statistical time series via StatisticSearch."""
    parts = [
        BASE_URL,
        "StatisticSearch",
        api_key,
        "json",
        lang,
        str(start),
        str(end),
        stat_code,
        cycle,
        start_date,
        end_date,
    ]
    if item_code:
        parts.append(item_code)
    url = "/".join(parts) + "/"
    return _extract_rows(http_get_json(url), "StatisticSearch")


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Bank of Korea ECOS official API scraper")
    parser.add_argument(
        "--api-key",
        default=os.environ.get("ECOS_API_KEY", "sample"),
        help="ECOS API key (defaults to 'sample')",
    )
    parser.add_argument("--lang", default="kr", choices=["kr", "en"])

    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_tables = sub.add_parser("tables", parents=[out_parent], help="List statistical tables")
    p_tables.add_argument("--stat-code", default="", help="Optional stat table code filter")
    p_tables.add_argument("--start", type=int, default=1)
    p_tables.add_argument("--end", type=int, default=50)

    p_items = sub.add_parser("items", parents=[out_parent], help="List item codes for a statistical table")
    p_items.add_argument("--stat-code", required=True, help="Stat table code (e.g. 721Y001)")
    p_items.add_argument("--start", type=int, default=1)
    p_items.add_argument("--end", type=int, default=50)

    p_search = sub.add_parser("search", parents=[out_parent], help="Query statistical series")
    p_search.add_argument("--stat-code", required=True, help="Stat table code (e.g. 721Y001)")
    p_search.add_argument("--cycle", required=True, choices=["A", "S", "Q", "M", "SM", "D"], help="Cycle (A/Q/M/D)")
    p_search.add_argument("--start-date", required=True, help="Start period (e.g. 202501)")
    p_search.add_argument("--end-date", required=True, help="End period (e.g. 202612)")
    p_search.add_argument("--item-code", default="", help="Optional item code (e.g. 1010000)")
    p_search.add_argument("--start", type=int, default=1)
    p_search.add_argument("--end", type=int, default=100)

    args = parser.parse_args()
    api_key = args.api_key.strip() or "sample"

    if args.command == "tables":
        result = fetch_tables(api_key, stat_code=args.stat_code, start=args.start, end=args.end, lang=args.lang)
    elif args.command == "items":
        result = fetch_items(api_key, stat_code=args.stat_code, start=args.start, end=args.end, lang=args.lang)
    else:
        result = fetch_statistics(
            api_key,
            stat_code=args.stat_code,
            cycle=args.cycle,
            start_date=args.start_date,
            end_date=args.end_date,
            item_code=args.item_code,
            start=args.start,
            end=args.end,
            lang=args.lang,
        )

    save_output(result, args.out)


if __name__ == "__main__":
    main()
