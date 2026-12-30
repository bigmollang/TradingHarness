"""SEC EDGAR Form 13F-HR institutional holdings scraper (zero external dependencies).

Official Docs: https://www.sec.gov/edgar/searchedgar/accessing-edgar-data
Auth: None required; descriptive User-Agent header is mandatory (<= 10 req/sec).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, http_request, load_env_file, save_output

SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions"
SEC_ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data"
SEC_EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
DEFAULT_USER_AGENT = "M01ScraperResearch contact@m01-research.org"


def _sec_headers() -> dict[str, str]:
    ua = os.environ.get("SEC_EDGAR_USER_AGENT", "").strip() or DEFAULT_USER_AGENT
    return {"User-Agent": ua, "Accept-Encoding": "identity"}


def _sec_get_json(url: str, params: dict[str, Any] | None = None) -> Any:
    time.sleep(0.15)
    return http_get_json(url, params=params, headers=_sec_headers(), timeout=25)


def _sec_get_bytes(url: str) -> bytes:
    time.sleep(0.15)
    return http_request(url, method="GET", headers=_sec_headers(), timeout=25)


def _normalize_cik(cik: str) -> tuple[str, str]:
    digits = "".join(ch for ch in cik if ch.isdigit())
    if not digits:
        raise ValueError(f"Invalid CIK: {cik}")
    return digits.zfill(10), str(int(digits))


def search_13f_filers(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search institutional 13F-HR filers via SEC EDGAR EFTS."""
    payload = _sec_get_json(SEC_EFTS_URL, params={"q": f'"{query}"', "forms": "13F-HR"})
    hits = (payload.get("hits") or {}).get("hits") or []
    seen_ciks: set[str] = set()
    rows: list[dict[str, Any]] = []
    for hit in hits:
        src = hit.get("_source") or {}
        ciks = src.get("ciks") or []
        names = src.get("display_names") or []
        if not ciks:
            continue
        cik10 = str(ciks[0]).zfill(10)
        if cik10 in seen_ciks:
            continue
        seen_ciks.add(cik10)
        rows.append(
            {
                "cik": cik10,
                "entity_name": names[0] if names else "",
                "form": src.get("form"),
                "latest_file_date": src.get("file_date"),
                "latest_period_ending": src.get("period_ending"),
                "accession_number": src.get("adsh"),
            }
        )
        if len(rows) >= limit:
            break
    return rows


def list_13f_filings(cik: str, limit: int = 10, include_amendments: bool = True) -> dict[str, Any]:
    """List recent 13F-HR filings for a fund CIK from data.sec.gov/submissions."""
    cik10, _ = _normalize_cik(cik)
    payload = _sec_get_json(f"{SEC_SUBMISSIONS_URL}/CIK{cik10}.json")
    recent = (payload.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    acc_nums = recent.get("accessionNumber") or []
    filing_dates = recent.get("filingDate") or []
    report_dates = recent.get("reportDate") or []
    primary_docs = recent.get("primaryDocument") or []

    allowed_forms = {"13F-HR", "13F-HR/A"} if include_amendments else {"13F-HR"}
    filings: list[dict[str, Any]] = []
    for idx, form in enumerate(forms):
        if form not in allowed_forms:
            continue
        filings.append(
            {
                "cik": cik10,
                "entity_name": payload.get("name"),
                "form": form,
                "reportDate": report_dates[idx] if idx < len(report_dates) else "",
                "filingDate": filing_dates[idx] if idx < len(filing_dates) else "",
                "accessionNumber": acc_nums[idx] if idx < len(acc_nums) else "",
                "primaryDocument": primary_docs[idx] if idx < len(primary_docs) else "",
            }
        )
        if len(filings) >= limit:
            break
    return {"cik": cik10, "entity_name": payload.get("name"), "filings": filings}


def _find_infotable_xml_url(cik_int: str, accession_number: str) -> str:
    acc_nodash = accession_number.replace("-", "")
    base_dir = f"{SEC_ARCHIVES_URL}/{cik_int}/{acc_nodash}"
    idx_data = _sec_get_json(f"{base_dir}/index.json")
    items = ((idx_data.get("directory") or {}).get("item")) or []

    xml_candidates: list[str] = []
    for item in items:
        name = str(item.get("name") or "")
        lower = name.lower()
        if not lower.endswith(".xml"):
            continue
        if "primary_doc" in lower:
            continue
        if "info" in lower or "table" in lower:
            xml_candidates.insert(0, name)
        else:
            xml_candidates.append(name)

    for candidate in xml_candidates:
        url = f"{base_dir}/{candidate}"
        raw = _sec_get_bytes(url)
        if b"infoTable" in raw or b"infotable" in raw.lower():
            return url
    raise RuntimeError(f"Could not locate 13F infoTable XML in {base_dir}")


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _parse_infotable_xml(xml_bytes: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_bytes.decode("utf-8", errors="replace"))
    rows: list[dict[str, Any]] = []
    for elem in root.iter():
        if _local_tag(elem.tag) != "infoTable":
            continue
        row: dict[str, Any] = {
            "nameOfIssuer": "",
            "titleOfClass": "",
            "cusip": "",
            "value": 0,
            "shares": 0,
            "shrsOrPrn": "",
            "putCall": "",
            "investmentDiscretion": "",
            "votingSole": 0,
            "votingShared": 0,
            "votingNone": 0,
        }
        for child in elem:
            ctag = _local_tag(child.tag)
            text = (child.text or "").strip()
            if ctag in ("nameOfIssuer", "titleOfClass", "cusip", "putCall", "investmentDiscretion"):
                row[ctag] = text
            elif ctag == "value":
                row["value"] = int(float(text)) if text else 0
            elif ctag == "shrsOrPrnAmt":
                for sub in child:
                    stag = _local_tag(sub.tag)
                    stext = (sub.text or "").strip()
                    if stag == "sshPrnamt":
                        row["shares"] = int(float(stext)) if stext else 0
                    elif stag == "sshPrnamtType":
                        row["shrsOrPrn"] = stext
            elif ctag == "votingAuthority":
                for sub in child:
                    stag = _local_tag(sub.tag)
                    stext = (sub.text or "").strip()
                    val = int(float(stext)) if stext else 0
                    if stag == "Sole":
                        row["votingSole"] = val
                    elif stag == "Shared":
                        row["votingShared"] = val
                    elif stag == "None":
                        row["votingNone"] = val
        rows.append(row)
    return rows


def fetch_13f_holdings(
    cik: str,
    accession_number: str | None = None,
    aggregate: bool = True,
) -> list[dict[str, Any]]:
    """Fetch and parse a 13F-HR holdings table for a fund CIK."""
    cik10, cik_int = _normalize_cik(cik)
    meta_info = list_13f_filings(cik10, limit=10, include_amendments=True)
    filings = meta_info["filings"]
    if not filings:
        raise RuntimeError(f"No 13F-HR filings found for CIK {cik10}")

    target = filings[0]
    if accession_number:
        matched = [f for f in filings if f["accessionNumber"] == accession_number]
        if matched:
            target = matched[0]
        else:
            target = {
                "cik": cik10,
                "entity_name": meta_info["entity_name"],
                "form": "13F-HR",
                "reportDate": "",
                "filingDate": "",
                "accessionNumber": accession_number,
            }

    xml_url = _find_infotable_xml_url(cik_int, target["accessionNumber"])
    xml_bytes = _sec_get_bytes(xml_url)
    raw_rows = _parse_infotable_xml(xml_bytes)

    if aggregate:
        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        for r in raw_rows:
            key = (r["cusip"], r["putCall"])
            if key not in grouped:
                grouped[key] = dict(r)
            else:
                grouped[key]["value"] += r["value"]
                grouped[key]["shares"] += r["shares"]
                grouped[key]["votingSole"] += r["votingSole"]
                grouped[key]["votingShared"] += r["votingShared"]
                grouped[key]["votingNone"] += r["votingNone"]
        rows = list(grouped.values())
    else:
        rows = raw_rows

    total_value = sum(r["value"] for r in rows) or 1
    rows.sort(key=lambda x: x["value"], reverse=True)
    for r in rows:
        r["pct_portfolio"] = round((r["value"] / total_value) * 100.0, 4)
        r["cik"] = cik10
        r["entity_name"] = target["entity_name"]
        r["reportDate"] = target["reportDate"]
        r["filingDate"] = target["filingDate"]
        r["accessionNumber"] = target["accessionNumber"]
    return rows


def diff_13f_quarters(cik: str) -> list[dict[str, Any]]:
    """Compare the latest two distinct reportDate 13F-HR filings for QoQ position changes."""
    cik10, _ = _normalize_cik(cik)
    meta_info = list_13f_filings(cik10, limit=15, include_amendments=False)
    filings = meta_info["filings"]
    distinct_filings: list[dict[str, Any]] = []
    seen_periods: set[str] = set()
    for f in filings:
        rd = f.get("reportDate") or f["accessionNumber"]
        if rd not in seen_periods:
            seen_periods.add(rd)
            distinct_filings.append(f)
        if len(distinct_filings) == 2:
            break

    if len(distinct_filings) < 2:
        raise RuntimeError(f"Need at least 2 distinct 13F-HR quarters for CIK {cik10}")

    curr_rows = fetch_13f_holdings(cik10, accession_number=distinct_filings[0]["accessionNumber"], aggregate=True)
    prev_rows = fetch_13f_holdings(cik10, accession_number=distinct_filings[1]["accessionNumber"], aggregate=True)

    curr_map = {(r["cusip"], r["putCall"]): r for r in curr_rows}
    prev_map = {(r["cusip"], r["putCall"]): r for r in prev_rows}
    all_keys = set(curr_map.keys()) | set(prev_map.keys())

    diffs: list[dict[str, Any]] = []
    for key in all_keys:
        c = curr_map.get(key)
        p = prev_map.get(key)
        curr_shares = c["shares"] if c else 0
        prev_shares = p["shares"] if p else 0
        curr_val = c["value"] if c else 0
        prev_val = p["value"] if p else 0
        shares_diff = curr_shares - prev_shares

        if prev_shares == 0 and curr_shares > 0:
            status = "NEW"
            pct_chg = 100.0
        elif curr_shares == 0 and prev_shares > 0:
            status = "SOLD_OUT"
            pct_chg = -100.0
        elif shares_diff > 0:
            status = "INCREASED"
            pct_chg = round((shares_diff / prev_shares) * 100.0, 2)
        elif shares_diff < 0:
            status = "DECREASED"
            pct_chg = round((shares_diff / prev_shares) * 100.0, 2)
        else:
            status = "UNCHANGED"
            pct_chg = 0.0

        ref = c or p
        diffs.append(
            {
                "cusip": key[0],
                "putCall": key[1],
                "nameOfIssuer": ref["nameOfIssuer"] if ref else "",
                "status": status,
                "curr_reportDate": distinct_filings[0]["reportDate"],
                "prev_reportDate": distinct_filings[1]["reportDate"],
                "curr_shares": curr_shares,
                "prev_shares": prev_shares,
                "shares_diff": shares_diff,
                "shares_diff_pct": pct_chg,
                "curr_value": curr_val,
                "prev_value": prev_val,
                "curr_pct_portfolio": c["pct_portfolio"] if c else 0.0,
            }
        )

    diffs.sort(key=lambda x: (x["curr_value"], abs(x["shares_diff"])), reverse=True)
    return diffs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SEC EDGAR Form 13F-HR Hedge Fund Holdings Scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="Search 13F-HR filers by fund/manager name")
    p_search.add_argument("--query", required=True, help="Fund name (e.g. 'Berkshire Hathaway')")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.add_argument("--out")

    p_filings = sub.add_parser("filings", help="List recent 13F-HR filings for a CIK")
    p_filings.add_argument("--cik", required=True, help="SEC CIK (e.g. 0001067983)")
    p_filings.add_argument("--limit", type=int, default=10)
    p_filings.add_argument("--out")

    p_hold = sub.add_parser("holdings", help="Fetch parsed 13F-HR holdings table")
    p_hold.add_argument("--cik", required=True, help="SEC CIK (e.g. 0001067983)")
    p_hold.add_argument("--accession", help="Optional specific accessionNumber")
    p_hold.add_argument("--raw", action="store_true", help="Keep unaggregated manager sub-rows")
    p_hold.add_argument("--out")

    p_diff = sub.add_parser("diff", help="Compare latest two 13F-HR quarters (QoQ changes)")
    p_diff.add_argument("--cik", required=True, help="SEC CIK (e.g. 0001067983)")
    p_diff.add_argument("--out")

    return parser


def main() -> None:
    load_env_file()
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "search":
        data = search_13f_filers(args.query, limit=args.limit)
    elif args.command == "filings":
        data = list_13f_filings(args.cik, limit=args.limit)["filings"]
    elif args.command == "holdings":
        data = fetch_13f_holdings(args.cik, accession_number=args.accession, aggregate=not args.raw)
    elif args.command == "diff":
        data = diff_13f_quarters(args.cik)
    else:
        raise ValueError(f"Unsupported command: {args.command}")

    save_output(data, args.out)


if __name__ == "__main__":
    main()
