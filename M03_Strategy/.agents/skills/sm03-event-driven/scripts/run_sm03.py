"""SM03 Event-Driven Strategy Runner (S2M01, S2M02, S2M03, S2M04)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import build_sm03_input, format_report, load_json_or_default, write_strategy_report

DEFAULT_DEMO: dict[str, Any] = {
    "s2m01_spinoffs": [
        {
            "ticker": "NEWCO_A",
            "days_since_listing": 7,
            "debt_to_equity_pct": 45.0,
            "core_op_margin_pct": 14.5,
            "post_split_drop_pct": -18.0,
            "selling_volume_ratio": 2.4,
        },
        {
            "ticker": "DEBT_DUMP_B",
            "days_since_listing": 4,
            "debt_to_equity_pct": 210.0,
            "core_op_margin_pct": 4.0,
            "post_split_drop_pct": -22.0,
            "selling_volume_ratio": 2.1,
        },
    ],
    "s2m02_buybacks": [
        {
            "ticker": "005380.KS",
            "trust_contract_or_cancel_filed": True,
            "tsr_pct": 6.2,
            "cancellation_ratio_pct": 2.5,
            "fcf_to_dividend_ratio": 1.85,
        },
        {
            "ticker": "TALK_ONLY_CO",
            "trust_contract_or_cancel_filed": False,
            "tsr_pct": 5.0,
            "cancellation_ratio_pct": 0.0,
            "fcf_to_dividend_ratio": 0.9,
        },
    ],
    "s2m03_pre_earnings": [
        {
            "ticker": "267260.KS",
            "hs_export_yoy_pct": 42.0,
            "asp_yoy_pct": 12.5,
            "backlog_yoy_pct": 35.0,
            "utilization_pct": 94.0,
            "book_to_bill": 1.32,
        }
    ],
    "s2m04_index_events": [
        {
            "ticker": "INDEX_ADD_X",
            "index_name": "MSCI Korea",
            "estimated_inflow_krw": 180_000_000_000,
            "adtv_krw": 30_000_000_000,
            "days_to_rebalance": 8,
            "pre_announcement_runup_pct": 6.5,
        }
    ],
}


def run_s2m01_spinoff(data: dict[str, Any]) -> dict[str, Any]:
    results = []
    for item in data.get("s2m01_spinoffs", []):
        passed = (
            float(item["debt_to_equity_pct"]) <= 120.0
            and float(item["core_op_margin_pct"]) >= 8.0
            and float(item["post_split_drop_pct"]) <= -10.0
            and float(item["selling_volume_ratio"]) >= 1.5
        )
        results.append(
            {
                "ticker": item["ticker"],
                "passed": passed,
                "action": "STAGED_BUY" if passed else "SKIP",
                "debt_to_equity_pct": item["debt_to_equity_pct"],
                "core_op_margin_pct": item["core_op_margin_pct"],
                "post_split_drop_pct": item["post_split_drop_pct"],
            }
        )
    return {"strategy": "S2M01_Spinoff_Split", "candidates": results}


def run_s2m02_shareholder_return(data: dict[str, Any]) -> dict[str, Any]:
    results = []
    for item in data.get("s2m02_buybacks", []):
        verified = bool(item.get("trust_contract_or_cancel_filed", False))
        fcf_cov = float(item["fcf_to_dividend_ratio"])
        passed = verified and fcf_cov >= 1.2 and float(item["tsr_pct"]) >= 4.0
        results.append(
            {
                "ticker": item["ticker"],
                "passed": passed,
                "verified_filing_executed": verified,
                "tsr_pct": item["tsr_pct"],
                "cancellation_ratio_pct": item["cancellation_ratio_pct"],
                "fcf_to_dividend_ratio": fcf_cov,
            }
        )
    return {"strategy": "S2M02_Shareholder_Return", "candidates": results}


def run_s2m03_pre_earnings(data: dict[str, Any]) -> dict[str, Any]:
    results = []
    for item in data.get("s2m03_pre_earnings", []):
        btb = float(item["book_to_bill"])
        passed = (
            float(item["hs_export_yoy_pct"]) >= 15.0
            and float(item["utilization_pct"]) >= 85.0
            and btb >= 1.05
        )
        results.append(
            {
                "ticker": item["ticker"],
                "passed": passed,
                "hs_export_yoy_pct": item["hs_export_yoy_pct"],
                "asp_yoy_pct": item["asp_yoy_pct"],
                "backlog_yoy_pct": item["backlog_yoy_pct"],
                "utilization_pct": item["utilization_pct"],
                "book_to_bill": btb,
            }
        )
    return {"strategy": "S2M03_Pre_Earnings_Drift", "candidates": results}


def run_s2m04_index_rebalancing(data: dict[str, Any]) -> dict[str, Any]:
    results = []
    for item in data.get("s2m04_index_events", []):
        adtv = float(item["adtv_krw"])
        days_to_cover = float(item["estimated_inflow_krw"]) / adtv if adtv > 0 else 0.0
        runup = float(item["pre_announcement_runup_pct"])
        passed = days_to_cover >= 3.0 and runup < 15.0 and int(item["days_to_rebalance"]) >= 2
        results.append(
            {
                "ticker": item["ticker"],
                "index_name": item["index_name"],
                "passed": passed,
                "days_to_cover_inflow": round(days_to_cover, 2),
                "days_to_rebalance": item["days_to_rebalance"],
                "pre_announcement_runup_pct": runup,
            }
        )
    return {"strategy": "S2M04_Index_Rebalancing", "candidates": results}


def run(data: dict[str, Any], strategy: str = "all") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if strategy in ("all", "s2m01"):
        out["S2M01"] = run_s2m01_spinoff(data)
    if strategy in ("all", "s2m02"):
        out["S2M02"] = run_s2m02_shareholder_return(data)
    if strategy in ("all", "s2m03"):
        out["S2M03"] = run_s2m03_pre_earnings(data)
    if strategy in ("all", "s2m04"):
        out["S2M04"] = run_s2m04_index_rebalancing(data)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM03 Event-Driven strategies.")
    parser.add_argument("--strategy", choices=["all", "s2m01", "s2m02", "s2m03", "s2m04"], default="all")
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--corp-codes", help="Comma-separated 8-digit Open DART corp_codes.")
    parser.add_argument("--hs-code", default="854231", help="HS code for S2M03 trade ASP tracking.")
    parser.add_argument("--country", default="US", help="2-letter country code for S2M03 trade tracking.")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.source == "m01-m02" and not args.demo:
        cc_list = [c.strip() for c in args.corp_codes.split(",") if c.strip()] if args.corp_codes else None
        data = build_sm03_input(corp_codes=cc_list, hs_code=args.hs_code, country=args.country)
    elif args.input and not args.demo:
        data = load_json_or_default(args.input, DEFAULT_DEMO)
    else:
        data = load_json_or_default(None, DEFAULT_DEMO)
    result = run(data, args.strategy)
    print(format_report("SM03 Event-Driven", result, args.output))
    if not args.no_report:
        rpath = write_strategy_report("SM03_Event_Driven", result, reports_dir=args.reports_dir, source="demo" if args.demo else args.source)
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
