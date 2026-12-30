"""Statistics Korea (KOSIS) OpenAPI scraper (zero external dependencies).

Official Docs: https://kosis.kr/openapi
Endpoint: https://kosis.kr/openapi/Param/statisticsParameterData.do
Auth: KOSIS_API_KEY
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, require_env, save_output

KOSIS_ENDPOINT = "https://kosis.kr/openapi/Param/statisticsParameterData.do"


def fetch_kosis_data(
    api_key: str,
    org_id: str,
    tbl_id: str,
    itm_id: str = "ALL",
    obj_l1: str = "ALL",
    prd_se: str = "M",
    start_prd_de: str | None = None,
    end_prd_de: str | None = None,
    newest_cnt: int | None = None,
    extra_objs: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Fetch statistical table rows from KOSIS OpenAPI."""
    params: dict[str, Any] = {
        "method": "getList",
        "apiKey": api_key,
        "orgId": org_id,
        "tblId": tbl_id,
        "itmId": itm_id,
        "objL1": obj_l1,
        "prdSe": prd_se,
        "format": "json",
        "jsonVD": "Y",
    }
    if extra_objs:
        params.update(extra_objs)
    if start_prd_de and end_prd_de:
        params["startPrdDe"] = start_prd_de
        params["endPrdDe"] = end_prd_de
    elif newest_cnt is not None:
        params["newEstPrdCnt"] = newest_cnt
    else:
        params["newEstPrdCnt"] = 10

    data = http_get_json(KOSIS_ENDPOINT, params=params)
    if isinstance(data, dict) and ("err" in data or "errMsg" in data):
        raise RuntimeError(f"KOSIS API error [{data.get('err')}]: {data.get('errMsg')}")
    if not isinstance(data, list):
        raise RuntimeError(f"Unexpected KOSIS response: {data}")
    return data


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Statistics Korea (KOSIS) OpenAPI scraper")
    parser.add_argument("--api-key", default=os.environ.get("KOSIS_API_KEY", ""), help="KOSIS API key")
    parser.add_argument("--org-id", required=True, help="Organization ID (e.g. 101)")
    parser.add_argument("--tbl-id", required=True, help="Table ID (e.g. DT_1IN1502)")
    parser.add_argument("--itm-id", default="ALL", help="Item ID (default: ALL)")
    parser.add_argument("--obj-l1", default="ALL", help="Object level 1 code (default: ALL)")
    parser.add_argument("--prd-se", default="M", choices=["Y", "Q", "M", "D"], help="Period cycle (Y/Q/M/D)")
    parser.add_argument("--start", dest="start_prd_de", help="Start period (e.g. 202401)")
    parser.add_argument("--end", dest="end_prd_de", help="End period (e.g. 202412)")
    parser.add_argument("--newest", type=int, help="Latest N periods (used if --start/--end omitted)")
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    api_key = args.api_key.strip() or require_env("KOSIS_API_KEY")
    rows = fetch_kosis_data(
        api_key=api_key,
        org_id=args.org_id,
        tbl_id=args.tbl_id,
        itm_id=args.itm_id,
        obj_l1=args.obj_l1,
        prd_se=args.prd_se,
        start_prd_de=args.start_prd_de,
        end_prd_de=args.end_prd_de,
        newest_cnt=args.newest,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
