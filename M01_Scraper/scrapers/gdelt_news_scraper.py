"""GDELT Project DOC 2.0 API scraper (zero external dependencies).

Official Docs: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
Endpoint: https://api.gdeltproject.org/api/v2/doc/doc
Auth: None required.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_request, save_output

GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"


def fetch_gdelt_articles(
    query: str,
    mode: str = "artlist",
    timespan: str = "7d",
    max_records: int = 50,
    sort: str = "DateDesc",
) -> list[dict[str, Any]]:
    """Query GDELT DOC 2.0 API for global news articles or timeline series."""
    normalized_query = query.strip()
    if " OR " in normalized_query and not (
        normalized_query.startswith("(") and normalized_query.endswith(")")
    ):
        normalized_query = f"({normalized_query})"

    params = {
        "query": normalized_query,
        "mode": mode,
        "format": "json",
        "timespan": timespan,
        "maxrecords": min(max(max_records, 1), 250),
        "sort": sort,
    }
    raw = http_request(GDELT_DOC_URL, method="GET", params=params, timeout=30)
    text = raw.decode("utf-8", errors="replace").strip()
    if not text.startswith("{") and not text.startswith("["):
        raise RuntimeError(f"GDELT API returned non-JSON response: {text[:200]}")
    import json
    payload = json.loads(text)
    if mode == "artlist":
        return payload.get("articles") or []
    return payload.get("timeline") or [payload]


def main() -> None:
    parser = argparse.ArgumentParser(description="GDELT Project DOC 2.0 API scraper")
    parser.add_argument("--query", required=True, help="Search query (e.g. 'semiconductor OR AI')")
    parser.add_argument("--mode", default="artlist", choices=["artlist", "timelinevol", "tonechart"])
    parser.add_argument("--timespan", default="7d", help="Relative window (e.g. 2h, 24h, 7d, 1m)")
    parser.add_argument("--max-records", type=int, default=50, help="Max articles (<=250)")
    parser.add_argument("--sort", default="DateDesc", choices=["DateDesc", "HybridRel", "ToneDesc", "ToneAsc"])
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    rows = fetch_gdelt_articles(
        query=args.query,
        mode=args.mode,
        timespan=args.timespan,
        max_records=args.max_records,
        sort=args.sort,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
