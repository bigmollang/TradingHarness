"""Google News RSS scraper (zero external dependencies).

Endpoints:
  - Top Headlines: https://news.google.com/rss
  - Search Feed:   https://news.google.com/rss/search
Auth: None required.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_request, save_output

GOOGLE_NEWS_RSS_BASE = "https://news.google.com/rss"
_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

_COUNTRY_EXCLUDE_RE = re.compile(
    r"(코스피|코스닥|증시|주가|지표|나스닥|다우|S&P\s?500|닛케이|상하이종합|환율\s?마감|"
    r"stock\s?market|stocks|shares|futures|index|dow\s?jones|nasdaq|nyse|ftse|dax|nikkei|rally|sell-?off)",
    re.IGNORECASE,
)
_COMPANY_EXCLUDE_RE = re.compile(
    r"(어닝|실적|영업이익|순이익|매출액|분기|주가|목표가|투자의견|배당|공매도|시총|주가전망|"
    r"earnings|quarterly|revenue|eps|profit|q[1-4]\b|stock|shares|price\s?target|upgrade|downgrade|dividend|market\s?cap|valuation)",
    re.IGNORECASE,
)

COUNTRY_NEWS_CONFIG: dict[str, dict[str, str]] = {
    "KR": {"mkt": "ko-KR", "hl": "ko", "gl": "KR", "ceid": "KR:ko", "q": "대한민국 사회 정책 산업 (연합뉴스 OR KBS OR 조선일보 OR 중앙일보)"},
    "US": {"mkt": "en-US", "hl": "en-US", "gl": "US", "ceid": "US:en", "q": "United States society policy infrastructure (Reuters OR AP OR NYT)"},
    "JP": {"mkt": "ja-JP", "hl": "ja", "gl": "JP", "ceid": "JP:ja", "q": "日本 社会 政策 技術 (NHK OR 日経 OR 共同通信)"},
    "CN": {"mkt": "en-US", "hl": "en-US", "gl": "US", "ceid": "US:en", "q": "China society policy technology (Reuters OR SCMP OR Xinhua)"},
    "TW": {"mkt": "zh-TW", "hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant", "q": "台灣 社會 政策 產業 (中央社 OR 聯合報)"},
    "DE": {"mkt": "de-DE", "hl": "de", "gl": "DE", "ceid": "DE:de", "q": "Deutschland Gesellschaft Politik (DW OR Spiegel OR Tagesschau)"},
    "FR": {"mkt": "fr-FR", "hl": "fr", "gl": "FR", "ceid": "FR:fr", "q": "France société politique (Le Monde OR AFP OR France 24)"},
    "GB": {"mkt": "en-GB", "hl": "en-GB", "gl": "GB", "ceid": "GB:en", "q": "UK society policy economy (BBC OR Reuters OR Financial Times)"},
    "CH": {"mkt": "en-US", "hl": "en-US", "gl": "US", "ceid": "US:en", "q": "Switzerland society policy science (Swissinfo OR Reuters)"},
    "NL": {"mkt": "en-US", "hl": "en-US", "gl": "US", "ceid": "US:en", "q": "Netherlands society policy technology (NL Times OR Reuters)"},
    "IN": {"mkt": "en-IN", "hl": "en-IN", "gl": "IN", "ceid": "IN:en", "q": "India society policy infrastructure (The Hindu OR Reuters OR PTI)"},
    "SA": {"mkt": "en-US", "hl": "en-US", "gl": "US", "ceid": "US:en", "q": "Saudi Arabia society policy Vision 2030 (Arab News OR Reuters)"},
}


def translate_to_korean(text: str) -> str:
    """Translate non-Korean text into Korean via Google Translate public endpoint."""
    if not text or re.search(r"[가-힣]", text):
        return text
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=ko&dt=t&q="
            + urllib.parse.quote(text)
        )
        raw = http_request(url, method="GET", headers={"User-Agent": _BROWSER_UA}, timeout=4)
        res = json.loads(raw.decode("utf-8"))
        translated = "".join(seg[0] for seg in res[0] if seg and seg[0])
        return translated.strip() or text
    except Exception:
        return text


def _extract_og_image(article_url: str) -> str:
    if not article_url or not article_url.startswith(("https://", "http://")):
        return ""
    try:
        raw = http_request(article_url, method="GET", headers={"User-Agent": _BROWSER_UA}, timeout=3)
        text = raw.decode("utf-8", errors="replace")[:60000]
        for pattern in (
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
            r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
        ):
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                img = html.unescape(m.group(1)).strip()
                if img.startswith(("https://", "http://")):
                    return img
    except Exception:
        pass
    return ""


def fetch_news_with_thumbnails(
    query: str, mode: str = "country", iso: str = "", limit: int = 4
) -> list[dict[str, str]]:
    """Fetch filtered, Korean-translated major news headlines and representative thumbnails."""
    iso_up = iso.strip().upper()
    if mode == "country":
        cfg = COUNTRY_NEWS_CONFIG.get(iso_up, {})
        search_q = cfg.get("q") or f"{query} society government policy"
        mkt = cfg.get("mkt", "en-US")
        hl = cfg.get("hl", "en")
        gl = cfg.get("gl", iso_up if len(iso_up) == 2 else "US")
        ceid = cfg.get("ceid", f"{gl}:en")
        exclude_re = _COUNTRY_EXCLUDE_RE
    else:
        if iso_up == "KR":
            search_q = f'"{query}" (신기술 OR 신제품 OR 국책과제 OR 개발 OR 출시 OR 연구 OR 수주)'
            mkt, hl, gl, ceid = "ko-KR", "ko", "KR", "KR:ko"
        else:
            search_q = f'"{query}" (technology OR "new product" OR launch OR R&D OR breakthrough OR contract OR project)'
            mkt, hl, gl, ceid = "en-US", "en-US", "US", "US:en"
        exclude_re = _COMPANY_EXCLUDE_RE

    raw_items: list[dict[str, str]] = []
    try:
        bing_url = (
            "https://www.bing.com/news/search?q="
            + urllib.parse.quote(search_q)
            + f"&format=rss&mkt={mkt}"
        )
        raw = http_request(bing_url, method="GET", headers={"User-Agent": _BROWSER_UA}, timeout=5)
        root = ET.fromstring(raw.decode("utf-8", errors="replace"))
        for item in root.findall("./channel/item")[: limit * 4]:
            title = (item.findtext("title") or "").strip()
            if not title or exclude_re.search(title):
                continue
            raw_link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            parsed_q = parse_qs(urlparse(raw_link).query)
            real_link = parsed_q.get("url", [raw_link])[0]
            source = ""
            thumb = ""
            for child in item:
                tag_lower = child.tag.lower()
                if tag_lower.endswith("source") and child.text:
                    source = child.text.strip()
                elif tag_lower.endswith("image") and child.text:
                    thumb = child.text.strip()
            raw_items.append({
                "title": title,
                "original_title": title,
                "link": real_link,
                "source": source or "Major Press",
                "pubDate": pub_date,
                "thumbnail": thumb,
            })
            if len(raw_items) >= limit:
                break
    except Exception:
        pass

    if len(raw_items) < limit:
        try:
            g_url = (
                f"{GOOGLE_NEWS_RSS_BASE}/search?q="
                + urllib.parse.quote(search_q)
                + f"&hl={hl}&gl={gl}&ceid={urllib.parse.quote(ceid)}"
            )
            raw = http_request(g_url, method="GET", headers={"User-Agent": _BROWSER_UA}, timeout=5)
            root = ET.fromstring(raw.decode("utf-8", errors="replace"))
            seen_titles = {it["title"] for it in raw_items}
            for item in root.findall("./channel/item")[: limit * 4]:
                title = (item.findtext("title") or "").strip()
                if not title or title in seen_titles or exclude_re.search(title):
                    continue
                seen_titles.add(title)
                src_el = item.find("source")
                raw_items.append({
                    "title": title,
                    "original_title": title,
                    "link": (item.findtext("link") or "").strip(),
                    "source": (src_el.text or "").strip() if src_el is not None else "Google News",
                    "pubDate": (item.findtext("pubDate") or "").strip(),
                    "thumbnail": "",
                })
                if len(raw_items) >= limit:
                    break
        except Exception:
            pass

    items = raw_items[:limit]
    need_thumb = [it for it in items if not it["thumbnail"] and "news.google.com" not in it["link"]]
    need_trans = [it for it in items if not re.search(r"[가-힣]", it["title"])]

    if need_thumb or need_trans:
        with ThreadPoolExecutor(max_workers=6) as pool:
            thumb_future = pool.map(_extract_og_image, [it["link"] for it in need_thumb]) if need_thumb else []
            trans_future = pool.map(translate_to_korean, [it["title"] for it in need_trans]) if need_trans else []
            for it, thumb in zip(need_thumb, thumb_future):
                if thumb:
                    it["thumbnail"] = thumb
            for it, ko_title in zip(need_trans, trans_future):
                it["title"] = ko_title

    return items


def fetch_google_news_rss(
    query: str | None = None,
    hl: str = "ko",
    gl: str = "KR",
    ceid: str = "KR:ko",
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Fetch and parse Google News RSS XML feed into structured dicts."""
    url = f"{GOOGLE_NEWS_RSS_BASE}/search" if query else GOOGLE_NEWS_RSS_BASE
    params: dict[str, Any] = {"hl": hl, "gl": gl, "ceid": ceid}
    if query:
        params["q"] = query

    raw = http_request(
        url,
        method="GET",
        params=params,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    root = ET.fromstring(raw.decode("utf-8", errors="replace"))
    rows: list[dict[str, Any]] = []
    for item in root.findall("./channel/item")[:limit]:
        source_el = item.find("source")
        rows.append(
            {
                "title": (item.findtext("title") or "").strip(),
                "link": (item.findtext("link") or "").strip(),
                "pubDate": (item.findtext("pubDate") or "").strip(),
                "source": (source_el.text or "").strip() if source_el is not None else "",
                "source_url": source_el.attrib.get("url", "") if source_el is not None else "",
                "guid": (item.findtext("guid") or "").strip(),
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Google News RSS scraper")
    parser.add_argument("--query", help="Search query (if omitted, fetches top headlines)")
    parser.add_argument("--hl", default="ko", help="Host language (e.g. ko, en-US)")
    parser.add_argument("--gl", default="KR", help="Country code (e.g. KR, US)")
    parser.add_argument("--ceid", default="KR:ko", help="Country:Language ID (e.g. KR:ko, US:en)")
    parser.add_argument("--limit", type=int, default=50, help="Max items to keep (RSS returns <=100)")
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    rows = fetch_google_news_rss(
        query=args.query,
        hl=args.hl,
        gl=args.gl,
        ceid=args.ceid,
        limit=args.limit,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
