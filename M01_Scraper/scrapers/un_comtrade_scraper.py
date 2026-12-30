"""UN Comtrade Public v1 Preview API scraper (zero external dependencies).

Official Docs: https://comtradeplus.un.org/
Endpoint: https://comtradeapi.un.org/public/v1/preview/{type}/{freq}/{cl}
Auth: None required for public preview (up to 500 records/request).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, save_output

UN_COMTRADE_PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview"


def fetch_un_comtrade(
    reporter_code: str,
    period: str,
    partner_code: str = "0",
    flow_code: str = "X",
    cmd_code: str = "TOTAL",
    trade_type: str = "C",
    freq: str = "A",
    classification: str = "HS",
    max_records: int = 500,
) -> list[dict[str, Any]]:
    """Fetch international trade flows from UN Comtrade Public v1 Preview API."""
    url = f"{UN_COMTRADE_PREVIEW_URL}/{trade_type}/{freq}/{classification}"
    params: dict[str, Any] = {
        "reporterCode": reporter_code,
        "period": period,
        "partnerCode": partner_code,
        "flowCode": flow_code,
        "cmdCode": cmd_code,
        "maxRecords": min(max_records, 500),
    }
    payload = http_get_json(url, params=params)
    if payload.get("error"):
        raise RuntimeError(f"UN Comtrade error: {payload['error']}")
    return payload.get("data") or []


def main() -> None:
    parser = argparse.ArgumentParser(description="UN Comtrade Public v1 Preview API scraper")
    parser.add_argument("--reporter", required=True, help="UN M49 reporter code (e.g. 410=Korea, 842=USA)")
    parser.add_argument("--period", required=True, help="Year or YYYYMM (e.g. 2024 or 202401)")
    parser.add_argument("--partner", default="0", help="Partner code (default: 0=World)")
    parser.add_argument("--flow", default="X", help="Flow code (X=Export, M=Import)")
    parser.add_argument("--cmd", default="TOTAL", help="Commodity HS code (default: TOTAL)")
    parser.add_argument("--type", dest="trade_type", default="C", choices=["C", "S"], help="C=Commodities, S=Services")
    parser.add_argument("--freq", default="A", choices=["A", "M"], help="A=Annual, M=Monthly")
    parser.add_argument("--cl", default="HS", help="Classification (HS, SITC, BEC)")
    parser.add_argument("--max-records", type=int, default=500, help="Max records (<=500)")
    parser.add_argument("--out", help="Output file path (.csv or .json)")

    args = parser.parse_args()
    rows = fetch_un_comtrade(
        reporter_code=args.reporter,
        period=args.period,
        partner_code=args.partner,
        flow_code=args.flow,
        cmd_code=args.cmd,
        trade_type=args.trade_type,
        freq=args.freq,
        classification=args.cl,
        max_records=args.max_records,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
