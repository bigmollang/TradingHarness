"""Official Financial Supervisory Service (FSS) Open DART API scraper.

Official Docs: https://opendart.fss.or.kr/
Auth: OPENDART_API_KEY (40-character crtfc_key)
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, http_request, load_env_file, require_env, save_output

BASE_URL = "https://opendart.fss.or.kr/api"


def _check_status(data: dict[str, Any]) -> dict[str, Any]:
    status = data.get("status")
    if status and status != "000":
        raise RuntimeError(f"Open DART API error [{status}]: {data.get('message', 'Unknown error')}")
    return data


def fetch_corp_codes(api_key: str, query: str | None = None) -> list[dict[str, str]]:
    """Download corpCode.xml ZIP and return corporation code mappings."""
    raw_zip = http_request(f"{BASE_URL}/corpCode.xml", params={"crtfc_key": api_key}, timeout=60)
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        xml_name = next((n for n in zf.namelist() if n.lower().endswith(".xml")), None)
        if not xml_name:
            raise RuntimeError("No XML file found inside corpCode.xml response.")
        root = ET.fromstring(zf.read(xml_name))

    results: list[dict[str, str]] = []
    q = query.strip().lower() if query else None
    for item in root.findall("list"):
        corp_code = (item.findtext("corp_code") or "").strip()
        corp_name = (item.findtext("corp_name") or "").strip()
        stock_code = (item.findtext("stock_code") or "").strip()
        modify_date = (item.findtext("modify_date") or "").strip()
        if q and q not in corp_name.lower() and q != stock_code.lower() and q != corp_code.lower():
            continue
        results.append(
            {
                "corp_code": corp_code,
                "corp_name": corp_name,
                "stock_code": stock_code,
                "modify_date": modify_date,
            }
        )
    return results


def fetch_disclosures(
    api_key: str,
    corp_code: str | None = None,
    bgn_de: str | None = None,
    end_de: str | None = None,
    pblntf_ty: str | None = None,
    page_no: int = 1,
    page_count: int = 100,
) -> list[dict[str, Any]]:
    """Query disclosure filings via /api/list.json."""
    data = _check_status(
        http_get_json(
            f"{BASE_URL}/list.json",
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bgn_de": bgn_de,
                "end_de": end_de,
                "pblntf_ty": pblntf_ty,
                "page_no": page_no,
                "page_count": page_count,
            },
        )
    )
    return data.get("list", [])


def fetch_company(api_key: str, corp_code: str) -> dict[str, Any]:
    """Query company overview via /api/company.json."""
    return _check_status(
        http_get_json(
            f"{BASE_URL}/company.json",
            params={"crtfc_key": api_key, "corp_code": corp_code},
        )
    )


def fetch_financials(
    api_key: str,
    corp_code: str,
    bsns_year: str,
    reprt_code: str = "11011",
) -> list[dict[str, Any]]:
    """Query single-company key financial accounts via /api/fnlttSinglAcnt.json."""
    data = _check_status(
        http_get_json(
            f"{BASE_URL}/fnlttSinglAcnt.json",
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bsns_year": bsns_year,
                "reprt_code": reprt_code,
            },
        )
    )
    return data.get("list", [])


def fetch_financials_full(
    api_key: str,
    corp_code: str,
    bsns_year: str,
    reprt_code: str = "11011",
    fs_div: str = "CFS",
) -> list[dict[str, Any]]:
    """Query full financial statements (BS/IS/CIS/CF) via /api/fnlttSinglAcntAll.json."""
    data = _check_status(
        http_get_json(
            f"{BASE_URL}/fnlttSinglAcntAll.json",
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bsns_year": bsns_year,
                "reprt_code": reprt_code,
                "fs_div": fs_div,
            },
        )
    )
    return data.get("list", [])


def fetch_major_shareholders(
    api_key: str,
    corp_code: str,
    bsns_year: str,
    reprt_code: str = "11011",
) -> list[dict[str, Any]]:
    """Query major shareholder status via /api/hyslrSttus.json for governance analysis."""
    data = _check_status(
        http_get_json(
            f"{BASE_URL}/hyslrSttus.json",
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bsns_year": bsns_year,
                "reprt_code": reprt_code,
            },
        )
    )
    return data.get("list", [])


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Open DART official API scraper")
    parser.add_argument("--api-key", default=os.environ.get("OPENDART_API_KEY", ""), help="Open DART crtfc_key")

    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_corp = sub.add_parser("corp-codes", parents=[out_parent], help="Download/search corporation codes")
    p_corp.add_argument("--query", help="Filter by company name, stock code, or corp_code")

    p_list = sub.add_parser("disclosures", parents=[out_parent], help="Search disclosure filings")
    p_list.add_argument("--corp-code", help="8-digit DART corp_code")
    p_list.add_argument("--bgn-de", help="Start date YYYYMMDD")
    p_list.add_argument("--end-de", help="End date YYYYMMDD")
    p_list.add_argument("--type", dest="pblntf_ty", help="Disclosure type (A=정기, B=주요사항, etc.)")
    p_list.add_argument("--page-no", type=int, default=1)
    p_list.add_argument("--page-count", type=int, default=100)

    p_comp = sub.add_parser("company", parents=[out_parent], help="Get company overview")
    p_comp.add_argument("--corp-code", required=True, help="8-digit DART corp_code")

    p_fin = sub.add_parser("financials", parents=[out_parent], help="Get single-company key financial accounts")
    p_fin.add_argument("--corp-code", required=True, help="8-digit DART corp_code")
    p_fin.add_argument("--year", required=True, help="Business year YYYY")
    p_fin.add_argument(
        "--report-code",
        default="11011",
        choices=["11013", "11012", "11014", "11011"],
        help="11013=1Q, 11012=Half, 11014=3Q, 11011=Annual",
    )

    p_fin_all = sub.add_parser("financials-full", parents=[out_parent], help="Get full BS/IS/CF statements")
    p_fin_all.add_argument("--corp-code", required=True, help="8-digit DART corp_code")
    p_fin_all.add_argument("--year", required=True, help="Business year YYYY")
    p_fin_all.add_argument(
        "--report-code",
        default="11011",
        choices=["11013", "11012", "11014", "11011"],
    )
    p_fin_all.add_argument("--fs-div", default="CFS", choices=["CFS", "OFS"], help="CFS=연결, OFS=별도")

    p_sh = sub.add_parser("shareholders", parents=[out_parent], help="Get major shareholder status (governance)")
    p_sh.add_argument("--corp-code", required=True, help="8-digit DART corp_code")
    p_sh.add_argument("--year", required=True, help="Business year YYYY")
    p_sh.add_argument(
        "--report-code",
        default="11011",
        choices=["11013", "11012", "11014", "11011"],
    )

    args = parser.parse_args()
    api_key = args.api_key.strip() or require_env("OPENDART_API_KEY")

    if args.command == "corp-codes":
        result: Any = fetch_corp_codes(api_key, query=args.query)
    elif args.command == "disclosures":
        result = fetch_disclosures(
            api_key,
            corp_code=args.corp_code,
            bgn_de=args.bgn_de,
            end_de=args.end_de,
            pblntf_ty=args.pblntf_ty,
            page_no=args.page_no,
            page_count=args.page_count,
        )
    elif args.command == "company":
        result = fetch_company(api_key, corp_code=args.corp_code)
    elif args.command == "financials-full":
        result = fetch_financials_full(
            api_key,
            corp_code=args.corp_code,
            bsns_year=args.year,
            reprt_code=args.report_code,
            fs_div=args.fs_div,
        )
    elif args.command == "shareholders":
        result = fetch_major_shareholders(
            api_key,
            corp_code=args.corp_code,
            bsns_year=args.year,
            reprt_code=args.report_code,
        )
    else:
        result = fetch_financials(
            api_key,
            corp_code=args.corp_code,
            bsns_year=args.year,
            reprt_code=args.report_code,
        )

    save_output(result, args.out)


if __name__ == "__main__":
    main()
