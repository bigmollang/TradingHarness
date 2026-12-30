"""FRED (Federal Reserve Economic Data) API scraper (zero external dependencies).

Official Docs: https://fred.stlouisfed.org/docs/api/fred/
Auth: FRED_API_KEY
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, require_env, save_output

FRED_BASE_URL = "https://api.stlouisfed.org/fred"


def fetch_fred_observations(
    api_key: str,
    series_id: str,
    start_date: str | None = None,
    end_date: str | None = None,
    units: str = "lin",
    frequency: str | None = None,
    sort_order: str = "desc",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Fetch time-series observations for a FRED series_id."""
    params: dict[str, Any] = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "units": units,
        "sort_order": sort_order,
        "limit": limit,
    }
    if start_date:
        params["observation_start"] = start_date
    if end_date:
        params["observation_end"] = end_date
    if frequency:
        params["frequency"] = frequency

    payload = http_get_json(f"{FRED_BASE_URL}/series/observations", params=params)
    if payload.get("error_code"):
        raise RuntimeError(f"FRED API error [{payload.get('error_code')}]: {payload.get('error_message')}")
    return [
        {
            "series_id": series_id,
            "date": item.get("date"),
            "value": item.get("value"),
            "realtime_start": item.get("realtime_start"),
            "realtime_end": item.get("realtime_end"),
        }
        for item in (payload.get("observations") or [])
    ]


def search_fred_series(api_key: str, query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search FRED series metadata by keyword."""
    params = {
        "search_text": query,
        "api_key": api_key,
        "file_type": "json",
        "limit": limit,
    }
    payload = http_get_json(f"{FRED_BASE_URL}/series/search", params=params)
    if payload.get("error_code"):
        raise RuntimeError(f"FRED API error [{payload.get('error_code')}]: {payload.get('error_message')}")
    return [
        {
            "id": item.get("id"),
            "title": item.get("title"),
            "frequency": item.get("frequency"),
            "units": item.get("units"),
            "observation_start": item.get("observation_start"),
            "observation_end": item.get("observation_end"),
        }
        for item in (payload.get("seriess") or [])
    ]


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="FRED API scraper")
    parser.add_argument("--api-key", default=os.environ.get("FRED_API_KEY", ""), help="FRED API key")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_obs = subparsers.add_parser("series", help="Fetch observations for a FRED series")
    p_obs.add_argument("--id", required=True, help="Series ID (e.g. CPIAUCSL, DGS10, FEDFUNDS, UNRATE)")
    p_obs.add_argument("--start", dest="start_date", help="Start date YYYY-MM-DD")
    p_obs.add_argument("--end", dest="end_date", help="End date YYYY-MM-DD")
    p_obs.add_argument("--units", default="lin", choices=["lin", "chg", "pch", "log"])
    p_obs.add_argument("--frequency", choices=["d", "w", "m", "q", "a"])
    p_obs.add_argument("--sort-order", default="desc", choices=["asc", "desc"])
    p_obs.add_argument("--limit", type=int, default=100)
    p_obs.add_argument("--out", help="Output file path (.csv or .json)")

    p_search = subparsers.add_parser("search", help="Search FRED series by keyword")
    p_search.add_argument("--query", required=True, help="Search text")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    api_key = args.api_key.strip() or require_env("FRED_API_KEY")

    if args.command == "series":
        rows = fetch_fred_observations(
            api_key=api_key,
            series_id=args.id,
            start_date=args.start_date,
            end_date=args.end_date,
            units=args.units,
            frequency=args.frequency,
            sort_order=args.sort_order,
            limit=args.limit,
        )
        save_output(rows, args.out)
    elif args.command == "search":
        rows = search_fred_series(api_key=api_key, query=args.query, limit=args.limit)
        save_output(rows, args.out)


if __name__ == "__main__":
    main()
