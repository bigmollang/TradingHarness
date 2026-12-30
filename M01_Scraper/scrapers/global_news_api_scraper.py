"""Global News APIs scraper for NewsAPI.org, GNews, and NewsData.io (zero external dependencies).

Official Docs:
  - NewsAPI.org: https://newsapi.org/docs/endpoints/everything (NEWSAPI_KEY)
  - GNews:       https://gnews.io/docs/v4 (GNEWS_API_KEY)
  - NewsData.io: https://newsdata.io/documentation (NEWSDATA_API_KEY)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, require_env, save_output


def fetch_newsapi(
    api_key: str,
    query: str,
    language: str = "en",
    sort_by: str = "publishedAt",
    page_size: int = 20,
    page: int = 1,
) -> list[dict[str, Any]]:
    """Fetch articles from NewsAPI.org /v2/everything."""
    params = {
        "q": query,
        "language": language,
        "sortBy": sort_by,
        "pageSize": min(max(page_size, 1), 100),
        "page": page,
    }
    payload = http_get_json(
        "https://newsapi.org/v2/everything",
        params=params,
        headers={"X-Api-Key": api_key},
    )
    if payload.get("status") != "ok":
        raise RuntimeError(f"NewsAPI error [{payload.get('code')}]: {payload.get('message')}")
    return [
        {
            "source": (item.get("source") or {}).get("name"),
            "author": item.get("author"),
            "title": item.get("title"),
            "description": item.get("description"),
            "url": item.get("url"),
            "publishedAt": item.get("publishedAt"),
        }
        for item in (payload.get("articles") or [])
    ]


def fetch_gnews(
    api_key: str,
    query: str,
    lang: str = "en",
    country: str | None = None,
    max_results: int = 10,
    sort_by: str = "publishedAt",
) -> list[dict[str, Any]]:
    """Fetch articles from GNews /api/v4/search."""
    params: dict[str, Any] = {
        "apikey": api_key,
        "q": query,
        "lang": lang,
        "max": max_results,
        "sortby": sort_by,
    }
    if country:
        params["country"] = country
    payload = http_get_json("https://gnews.io/api/v4/search", params=params)
    if "errors" in payload:
        raise RuntimeError(f"GNews error: {payload['errors']}")
    return [
        {
            "source": (item.get("source") or {}).get("name"),
            "title": item.get("title"),
            "description": item.get("description"),
            "url": item.get("url"),
            "publishedAt": item.get("publishedAt"),
        }
        for item in (payload.get("articles") or [])
    ]


def fetch_newsdata(
    api_key: str,
    query: str,
    language: str = "en",
    country: str | None = None,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch articles from NewsData.io /api/1/latest."""
    params: dict[str, Any] = {"apikey": api_key, "q": query, "language": language}
    if country:
        params["country"] = country
    if category:
        params["category"] = category
    payload = http_get_json("https://newsdata.io/api/1/latest", params=params)
    if payload.get("status") != "success":
        raise RuntimeError(f"NewsData error: {payload.get('results') or payload}")
    return [
        {
            "source_id": item.get("source_id"),
            "title": item.get("title"),
            "description": item.get("description"),
            "link": item.get("link"),
            "pubDate": item.get("pubDate"),
            "country": ",".join(item.get("country") or []),
            "category": ",".join(item.get("category") or []),
        }
        for item in (payload.get("results") or [])
    ]


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Global News APIs scraper (NewsAPI, GNews, NewsData)")
    subparsers = parser.add_subparsers(dest="provider", required=True)

    p_na = subparsers.add_parser("newsapi", help="Query NewsAPI.org /v2/everything")
    p_na.add_argument("--api-key", default=os.environ.get("NEWSAPI_KEY", ""))
    p_na.add_argument("--query", required=True)
    p_na.add_argument("--language", default="en")
    p_na.add_argument("--sort-by", default="publishedAt", choices=["relevancy", "popularity", "publishedAt"])
    p_na.add_argument("--page-size", type=int, default=20)
    p_na.add_argument("--page", type=int, default=1)
    p_na.add_argument("--out")

    p_gn = subparsers.add_parser("gnews", help="Query GNews /api/v4/search")
    p_gn.add_argument("--api-key", default=os.environ.get("GNEWS_API_KEY", ""))
    p_gn.add_argument("--query", required=True)
    p_gn.add_argument("--lang", default="en")
    p_gn.add_argument("--country")
    p_gn.add_argument("--max", dest="max_results", type=int, default=10)
    p_gn.add_argument("--sort-by", default="publishedAt", choices=["publishedAt", "relevance"])
    p_gn.add_argument("--out")

    p_nd = subparsers.add_parser("newsdata", help="Query NewsData.io /api/1/latest")
    p_nd.add_argument("--api-key", default=os.environ.get("NEWSDATA_API_KEY", ""))
    p_nd.add_argument("--query", required=True)
    p_nd.add_argument("--language", default="en")
    p_nd.add_argument("--country")
    p_nd.add_argument("--category")
    p_nd.add_argument("--out")

    args = parser.parse_args()
    if args.provider == "newsapi":
        key = args.api_key.strip() or require_env("NEWSAPI_KEY")
        rows = fetch_newsapi(key, args.query, args.language, args.sort_by, args.page_size, args.page)
    elif args.provider == "gnews":
        key = args.api_key.strip() or require_env("GNEWS_API_KEY")
        rows = fetch_gnews(key, args.query, args.lang, args.country, args.max_results, args.sort_by)
    else:
        key = args.api_key.strip() or require_env("NEWSDATA_API_KEY")
        rows = fetch_newsdata(key, args.query, args.language, args.country, args.category)
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
