"""Korea Customs Service (data.go.kr) Item Trade Statistics scraper (zero external dependencies).

Official Docs: https://www.data.go.kr/ (관세청_품목별 수출입실적)
Endpoint: https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList
Auth: DATA_GO_KR_SERVICE_KEY
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_request, load_env_file, require_env, save_output

CUSTOMS_ENDPOINT = "https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList"


def fetch_customs_trade(
    service_key: str,
    start_yymm: str,
    end_yymm: str,
    country_code: str,
    hs_code: str | None = None,
) -> list[dict[str, Any]]:
    """Query Korea Customs item-by-country import/export statistics (XML -> list of dicts)."""
    encoded_key = service_key if "%" in service_key else urllib.parse.quote(service_key, safe="")
    query_parts = [
        f"serviceKey={encoded_key}",
        f"strtYymm={urllib.parse.quote(start_yymm)}",
        f"endYymm={urllib.parse.quote(end_yymm)}",
        f"cntyCd={urllib.parse.quote(country_code.upper())}",
    ]
    if hs_code:
        query_parts.append(f"hsSgn={urllib.parse.quote(hs_code)}")

    url = f"{CUSTOMS_ENDPOINT}?{'&'.join(query_parts)}"
    raw = http_request(url, method="GET")
    root = ET.fromstring(raw.decode("utf-8", errors="replace"))

    result_code = root.findtext(".//header/resultCode")
    result_msg = root.findtext(".//header/resultMsg")
    if result_code is not None and result_code != "00":
        raise RuntimeError(f"Korea Customs API error [{result_code}]: {result_msg}")

    err_msg = root.findtext(".//cmmMsgHeader/errMsg")
    return_auth_msg = root.findtext(".//cmmMsgHeader/returnAuthMsg")
    if err_msg or return_auth_msg:
        raise RuntimeError(f"data.go.kr gateway error: {return_auth_msg or err_msg}")

    rows: list[dict[str, Any]] = []
    for item in root.findall(".//body/items/item"):
        row = {child.tag: (child.text or "").strip() for child in item}
        if row:
            rows.append(row)
    return rows


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Korea Customs Service Trade Statistics scraper")
    parser.add_argument(
        "--service-key",
        default=os.environ.get("DATA_GO_KR_SERVICE_KEY", ""),
        help="data.go.kr serviceKey",
    )
    parser.add_argument("--start", required=True, help="Start year-month YYYYMM (e.g. 202501)")
    parser.add_argument("--end", required=True, help="End year-month YYYYMM (e.g. 202512)")
    parser.add_argument("--country", required=True, help="2-letter country code (e.g. US, CN, JP)")
    parser.add_argument("--hs-code", help="Optional HS code (2/4/6/10 digits, e.g. 854232)")
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    service_key = args.service_key.strip() or require_env("DATA_GO_KR_SERVICE_KEY")
    rows = fetch_customs_trade(
        service_key=service_key,
        start_yymm=args.start,
        end_yymm=args.end,
        country_code=args.country,
        hs_code=args.hs_code,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
