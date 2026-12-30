"""Naver Search News API scraper (zero external dependencies).

Official Docs: https://developers.naver.com/docs/serviceapi/search/news/news.md
Endpoint: https://openapi.naver.com/v1/search/news.json
Auth: NAVER_CLIENT_ID, NAVER_CLIENT_SECRET
"""

from __future__ import annotations

import argparse
import html
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, require_env, save_output

NAVER_NEWS_URL = "https://openapi.naver.com/v1/search/news.json"
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(text: str | None) -> str:
    if not text:
        return ""
    return html.unescape(_TAG_RE.sub("", text)).strip()


def fetch_naver_news(
    client_id: str,
    client_secret: str,
    query: str,
    display: int = 20,
    start: int = 1,
    sort: str = "date",
) -> list[dict[str, Any]]:
    """Search Naver News articles via Naver Search OpenAPI."""
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }
    params = {
        "query": query,
        "display": min(max(display, 1), 100),
        "start": min(max(start, 1), 1000),
        "sort": sort,
    }
    payload = http_get_json(NAVER_NEWS_URL, params=params, headers=headers)
    if "errorCode" in payload:
        raise RuntimeError(f"Naver API error [{payload.get('errorCode')}]: {payload.get('errorMessage')}")

    return [
        {
            "title": _clean_html(item.get("title")),
            "description": _clean_html(item.get("description")),
            "originallink": item.get("originallink"),
            "link": item.get("link"),
            "pubDate": item.get("pubDate"),
        }
        for item in (payload.get("items") or [])
    ]


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Naver Search News API scraper")
    parser.add_argument("--client-id", default=os.environ.get("NAVER_CLIENT_ID", ""))
    parser.add_argument("--client-secret", default=os.environ.get("NAVER_CLIENT_SECRET", ""))
    parser.add_argument("--query", required=True, help="Search keyword")
    parser.add_argument("--display", type=int, default=20, help="Results per call (1-100)")
    parser.add_argument("--start", type=int, default=1, help="Start offset (1-1000)")
    parser.add_argument("--sort", default="date", choices=["date", "sim"], help="date or sim (relevance)")
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    client_id = args.client_id.strip() or require_env("NAVER_CLIENT_ID")
    client_secret = args.client_secret.strip() or require_env("NAVER_CLIENT_SECRET")

    rows = fetch_naver_news(
        client_id=client_id,
        client_secret=client_secret,
        query=args.query,
        display=args.display,
        start=args.start,
        sort=args.sort,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
