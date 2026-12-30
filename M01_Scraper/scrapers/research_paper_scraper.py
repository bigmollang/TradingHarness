"""Academic paper, R&D funding, and national research project scraper (zero dependencies).

Uses:
1. OpenAlex Public API (free, no API key required) for papers, abstracts,
   institutions, and funding/grant records.
2. Optional Korea NTIS / data.go.kr R&D project search when DATA_GO_KR_SERVICE_KEY is set.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, save_output

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
NTIS_PROJECT_URL = "https://apis.data.go.kr/1721000/msitresearchtask/getResearchTaskList"


def fetch_openalex_papers(
    query: str,
    per_page: int = 10,
    from_year: int | None = None,
) -> list[dict[str, Any]]:
    """Search OpenAlex works for frontier research papers, institutions, and funders."""
    params: dict[str, Any] = {
        "search": query,
        "per-page": max(1, min(per_page, 50)),
        "sort": "cited_by_count:desc",
    }
    if from_year is not None:
        params["filter"] = f"from_publication_date:{from_year}-01-01"

    data = http_get_json(OPENALEX_WORKS_URL, params=params)
    results: list[dict[str, Any]] = []
    for w in data.get("results", []):
        institutions: list[str] = []
        for auth in w.get("authorships", []):
            for inst in auth.get("institutions", []):
                name = inst.get("display_name")
                if name and name not in institutions:
                    institutions.append(name)
        funders = [
            f.get("funder_display_name")
            for f in w.get("grants", [])
            if f.get("funder_display_name")
        ]
        results.append(
            {
                "id": w.get("id"),
                "title": w.get("title"),
                "publication_year": w.get("publication_year"),
                "cited_by_count": w.get("cited_by_count", 0),
                "institutions": institutions[:5],
                "funders": funders[:5],
                "concepts": [c.get("display_name") for c in w.get("concepts", [])[:5] if c.get("display_name")],
            }
        )
    return results


def fetch_ntis_projects(
    keyword: str,
    institution: str | None = None,
    num_of_rows: int = 20,
) -> list[dict[str, Any]]:
    """Fetch Korean national R&D projects from data.go.kr when DATA_GO_KR_SERVICE_KEY is set."""
    load_env_file(Path(__file__).resolve().parent.parent / ".env")
    service_key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if not service_key:
        return []
    params: dict[str, Any] = {
        "serviceKey": service_key,
        "type": "json",
        "numOfRows": num_of_rows,
        "pageNo": 1,
        "taskNm": keyword,
    }
    if institution:
        params["orgNm"] = institution
    try:
        data = http_get_json(NTIS_PROJECT_URL, params=params)
        items = data.get("response", {}).get("body", {}).get("items", [])
        if isinstance(items, dict):
            items = items.get("item", [])
        return items if isinstance(items, list) else []
    except Exception:
        return []


def main() -> None:
    parser = argparse.ArgumentParser(description="M01 Research Paper & R&D Funding Scraper")
    parser.add_argument("--query", required=True, help="Research topic or technology keyword")
    parser.add_argument("--per-page", type=int, default=10)
    parser.add_argument("--from-year", type=int, default=None)
    parser.add_argument("--out", help="Optional output file (.json)")
    args = parser.parse_args()

    papers = fetch_openalex_papers(args.query, per_page=args.per_page, from_year=args.from_year)
    save_output(papers, args.out)


if __name__ == "__main__":
    main()
