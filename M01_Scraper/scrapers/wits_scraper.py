"""World Bank WITS (World Integrated Trade Solution) SDMX REST API scraper.

Official Docs: https://wits.worldbank.org/witsapiintro.aspx
Endpoint: https://wits.worldbank.org/API/V1/SDMX/V21/rest/data/{dataflow}/{key}
Auth: None required.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, save_output

WITS_SDMX_URL = "https://wits.worldbank.org/API/V1/SDMX/V21/rest/data"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
}


def _parse_sdmx_json(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten SDMX-JSON 2.1 series/observations into tabular rows."""
    structure = payload.get("structure") or {}
    dims = structure.get("dimensions") or {}
    series_dims = dims.get("series") or []
    obs_dims = dims.get("observation") or []
    time_values = obs_dims[0].get("values", []) if obs_dims else []

    data_sets = payload.get("dataSets") or []
    if not data_sets:
        return []

    series_map = data_sets[0].get("series") or {}
    rows: list[dict[str, Any]] = []

    for series_key, series_obj in series_map.items():
        indices = [int(idx) for idx in series_key.split(":")]
        base_row: dict[str, Any] = {}
        for dim_pos, dim_def in enumerate(series_dims):
            dim_id = dim_def.get("id", f"dim_{dim_pos}")
            values = dim_def.get("values") or []
            val_obj = values[indices[dim_pos]] if dim_pos < len(indices) and indices[dim_pos] < len(values) else {}
            base_row[dim_id] = val_obj.get("id")
            if val_obj.get("name") and val_obj.get("name") != val_obj.get("id"):
                base_row[f"{dim_id}_name"] = val_obj.get("name")

        observations = series_obj.get("observations") or {}
        for obs_idx_str, obs_vals in observations.items():
            obs_idx = int(obs_idx_str)
            period_obj = time_values[obs_idx] if obs_idx < len(time_values) else {}
            row = dict(base_row)
            row["period"] = period_obj.get("id") or period_obj.get("name")
            row["value"] = obs_vals[0] if isinstance(obs_vals, list) and obs_vals else None
            rows.append(row)

    rows.sort(key=lambda r: (str(r.get("period", "")), str(r.get("INDICATOR", ""))))
    return rows


def fetch_wits_series(
    dataflow: str,
    reporter: str,
    partner: str,
    product: str,
    indicator: str,
    start_year: int = 2018,
    end_year: int = 2023,
    freq: str = "A",
) -> list[dict[str, Any]]:
    """Fetch trade or tariff statistics from World Bank WITS SDMX REST API."""
    key = f"{freq}.{reporter}.{partner}.{product}.{indicator}"
    url = f"{WITS_SDMX_URL}/{dataflow}/{key}/"
    payload = http_get_json(
        url,
        params={
            "startPeriod": str(start_year),
            "endPeriod": str(end_year),
            "format": "JSON",
        },
        headers=DEFAULT_HEADERS,
        timeout=30,
    )
    return _parse_sdmx_json(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="World Bank WITS SDMX REST API scraper")

    common_parent = argparse.ArgumentParser(add_help=False)
    common_parent.add_argument("--reporter", default="KOR", help="Reporter ISO3 code (e.g. KOR, USA, CHN)")
    common_parent.add_argument("--partner", default="WLD", help="Partner ISO3 code (e.g. WLD, USA, CHN)")
    common_parent.add_argument("--product", default="Total", help="Product code (e.g. Total, 85, 87)")
    common_parent.add_argument("--start-year", type=int, default=2018)
    common_parent.add_argument("--end-year", type=int, default=2023)
    common_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_trade = sub.add_parser("trade", parents=[common_parent], help="Query WITS trade stats (DF_WITS_TradeStats_Trade)")
    p_trade.add_argument(
        "--indicator",
        default="XPRT-TRD-VL",
        help="Indicator (e.g. XPRT-TRD-VL exports, MPRT-TRD-VL imports, XPRT-SHR-IN-TTL-PRDN)",
    )

    p_tariff = sub.add_parser("tariff", parents=[common_parent], help="Query WITS tariff stats (DF_WITS_TradeStats_Tariff)")
    p_tariff.add_argument(
        "--indicator",
        default="AHS-WGHTD-AVRG",
        help="Tariff indicator (e.g. AHS-WGHTD-AVRG, AHS-SMPL-AVRG, MFN-WGHTD-AVRG)",
    )

    args = parser.parse_args()
    dataflow = "DF_WITS_TradeStats_Trade" if args.command == "trade" else "DF_WITS_TradeStats_Tariff"
    rows = fetch_wits_series(
        dataflow=dataflow,
        reporter=args.reporter,
        partner=args.partner,
        product=args.product,
        indicator=args.indicator,
        start_year=args.start_year,
        end_year=args.end_year,
    )
    save_output(rows, args.out)


if __name__ == "__main__":
    main()
