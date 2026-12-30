"""Official Public Data Portal (data.go.kr) FSC Stock Price Info API scraper.

Official Docs: https://www.data.go.kr/ (금융위원회_주식시세정보)
Endpoint: https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3
Auth: DATA_GO_KR_SERVICE_KEY (Decoding or Encoding key)
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, require_env, save_output

ENDPOINT = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3"


def fetch_stock_price_info(
    service_key: str,
    bas_dt: str | None = None,
    srtn_cd: str | None = None,
    itms_nm: str | None = None,
    page_no: int = 1,
    num_of_rows: int = 100,
) -> list[dict[str, Any]]:
    """Query daily KRX stock prices from data.go.kr FSC GetStockSecuritiesInfoService."""
    # If service_key already contains %xx URL encoding, keep it as-is; otherwise encode it.
    encoded_key = service_key if "%" in service_key else urllib.parse.quote(service_key, safe="")
    query_parts = [f"serviceKey={encoded_key}", "resultType=json", f"pageNo={page_no}", f"numOfRows={num_of_rows}"]
    if bas_dt:
        query_parts.append(f"basDt={urllib.parse.quote(bas_dt)}")
    if srtn_cd:
        query_parts.append(f"srtnCd={urllib.parse.quote(srtn_cd)}")
    if itms_nm:
        query_parts.append(f"itmsNm={urllib.parse.quote(itms_nm)}")

    url = f"{ENDPOINT}?{'&'.join(query_parts)}"
    data = http_get_json(url)
    header = data.get("response", {}).get("header", {})
    if header.get("resultCode") != "00":
        raise RuntimeError(f"data.go.kr API error [{header.get('resultCode')}]: {header.get('resultMsg')}")

    items = data.get("response", {}).get("body", {}).get("items", {}).get("item", [])
    if isinstance(items, dict):
        return [items]
    return items or []


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="data.go.kr FSC Stock Price Info scraper")
    parser.add_argument(
        "--service-key",
        default=os.environ.get("DATA_GO_KR_SERVICE_KEY", ""),
        help="data.go.kr serviceKey",
    )
    parser.add_argument("--date", dest="bas_dt", help="Base date YYYYMMDD (e.g. 20261218)")
    parser.add_argument("--code", dest="srtn_cd", help="6-digit stock code (e.g. 005930)")
    parser.add_argument("--name", dest="itms_nm", help="Stock name (e.g. 삼성전자)")
    parser.add_argument("--page-no", type=int, default=1)
    parser.add_argument("--num-of-rows", type=int, default=100)
    parser.add_argument("--out", help="Output file path (.json or .csv)")

    args = parser.parse_args()
    service_key = args.service_key.strip() or require_env("DATA_GO_KR_SERVICE_KEY")
    rows = fetch_stock_price_info(
        service_key=service_key,
        bas_dt=args.bas_dt,
        srtn_cd=args.srtn_cd,
        itms_nm=args.itms_nm,
        page_no=args.page_no,
        num_of_rows=args.num_of_rows,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
