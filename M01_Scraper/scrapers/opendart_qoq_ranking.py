"""Rank listed Korean companies by QoQ operating profit increase using Open DART API.

Uses:
  - /api/corpCode.xml (listed companies with 6-digit stock_code)
  - /api/fnlttMultiAcnt.json (batch up to 100 corp_codes per request)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import http_get_json, load_env_file, require_env, save_csv, save_json
from scrapers.opendart_scraper import BASE_URL, fetch_corp_codes

OP_PROFIT_NAMES = {"영업이익", "영업이익(손실)"}


def _parse_amount(val: str | None) -> int | None:
    if not val:
        return None
    cleaned = val.replace(",", "").strip()
    if not cleaned or cleaned == "-":
        return None
    try:
        return int(cleaned)
    except ValueError:
        try:
            return int(float(cleaned))
        except ValueError:
            return None


def _fetch_batch(api_key: str, corp_codes: list[str], year: str, reprt_code: str) -> list[dict[str, Any]]:
    data = http_get_json(
        f"{BASE_URL}/fnlttMultiAcnt.json",
        params={
            "crtfc_key": api_key,
            "corp_code": ",".join(corp_codes),
            "bsns_year": year,
            "reprt_code": reprt_code,
        },
        timeout=30,
    )
    if data.get("status") == "013":  # No data found for this batch
        return []
    if data.get("status") not in (None, "000"):
        raise RuntimeError(f"Open DART error [{data.get('status')}]: {data.get('message')}")
    return data.get("list", [])


def _extract_op_profit_map(
    rows: list[dict[str, Any]],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Map (corp_code, fs_div) -> {amount, currency, thstrm_nm, account_nm}."""
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        acct = (row.get("account_nm") or "").strip()
        if acct not in OP_PROFIT_NAMES:
            continue
        sj_div = (row.get("sj_div") or "").strip()
        if sj_div not in ("IS", "CIS"):
            continue
        corp_code = (row.get("corp_code") or "").strip()
        fs_div = (row.get("fs_div") or "").strip()
        amount = _parse_amount(row.get("thstrm_amount"))
        if not corp_code or fs_div not in ("CFS", "OFS") or amount is None:
            continue
        key = (corp_code, fs_div)
        # Prefer IS over CIS if both exist
        if key not in result or sj_div == "IS":
            result[key] = {
                "amount": amount,
                "currency": (row.get("currency") or "KRW").strip(),
                "thstrm_nm": (row.get("thstrm_nm") or "").strip(),
                "account_nm": acct,
            }
    return result


def collect_qoq_ranking(
    api_key: str,
    year: str = "2026",
    curr_reprt: str = "11014",
    prev_reprt: str = "11012",
    top_n: int = 10,
    max_workers: int = 6,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan all listed companies and rank by QoQ operating profit increase."""
    all_corps = fetch_corp_codes(api_key)
    listed = [c for c in all_corps if len(c["stock_code"]) == 6]
    corp_meta = {c["corp_code"]: c for c in listed}
    codes = list(corp_meta.keys())
    batches = [codes[i : i + 100] for i in range(0, len(codes), 100)]

    curr_rows: list[dict[str, Any]] = []
    prev_rows: list[dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        curr_futures = [pool.submit(_fetch_batch, api_key, b, year, curr_reprt) for b in batches]
        prev_futures = [pool.submit(_fetch_batch, api_key, b, year, prev_reprt) for b in batches]
        for fut in concurrent.futures.as_completed(curr_futures):
            curr_rows.extend(fut.result())
        for fut in concurrent.futures.as_completed(prev_futures):
            prev_rows.extend(fut.result())

    curr_map = _extract_op_profit_map(curr_rows)
    prev_map = _extract_op_profit_map(prev_rows)

    ranked: list[dict[str, Any]] = []
    for corp_code, meta in corp_meta.items():
        # Prefer CFS (연결) if both quarters have CFS; otherwise OFS (개별)
        chosen_fs: str | None = None
        for fs_div in ("CFS", "OFS"):
            if (corp_code, fs_div) in curr_map and (corp_code, fs_div) in prev_map:
                chosen_fs = fs_div
                break
        if not chosen_fs:
            continue

        c_info = curr_map[(corp_code, chosen_fs)]
        p_info = prev_map[(corp_code, chosen_fs)]
        if c_info["currency"] != "KRW" or p_info["currency"] != "KRW":
            continue

        q_curr = c_info["amount"]
        q_prev = p_info["amount"]
        diff = q_curr - q_prev
        pct = round((diff / abs(q_prev)) * 100, 2) if q_prev != 0 else None

        ranked.append(
            {
                "corp_code": corp_code,
                "stock_code": meta["stock_code"],
                "corp_name": meta["corp_name"],
                "fs_div": "연결" if chosen_fs == "CFS" else "개별",
                "prev_period": p_info["thstrm_nm"],
                "curr_period": c_info["thstrm_nm"],
                "prev_op_profit": q_prev,
                "curr_op_profit": q_curr,
                "op_profit_diff": diff,
                "op_profit_diff_eok": round(diff / 100_000_000, 2),
                "qoq_pct": pct,
            }
        )

    ranked.sort(key=lambda x: x["op_profit_diff"], reverse=True)
    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    return ranked[:top_n], ranked


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Rank listed companies by Open DART QoQ operating profit increase")
    parser.add_argument("--api-key", default=os.environ.get("OPENDART_API_KEY", ""))
    parser.add_argument("--year", default="2026")
    parser.add_argument("--curr-reprt", default="11014", help="Current quarter report code (default 11014=3Q)")
    parser.add_argument("--prev-reprt", default="11012", help="Previous quarter report code (default 11012=Half/2Q)")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out-csv", default="output/opendart_qoq_all.csv")
    parser.add_argument("--out-top-json", default="output/opendart_qoq_top10.json")

    args = parser.parse_args()
    api_key = args.api_key.strip() or require_env("OPENDART_API_KEY")

    top_rows, all_rows = collect_qoq_ranking(
        api_key=api_key,
        year=args.year,
        curr_reprt=args.curr_reprt,
        prev_reprt=args.prev_reprt,
        top_n=args.top,
    )
    save_csv(all_rows, args.out_csv)
    save_json(top_rows, args.out_top_json)
    print(f"Scanned {len(all_rows)} listed companies with valid Q2 & Q3 KRW operating profit.")
    for r in top_rows:
        pct_str = f"{r['qoq_pct']:+.2f}%" if r["qoq_pct"] is not None else "N/A"
        print(
            f"{r['rank']:>2}. {r['corp_name']} ({r['stock_code']}, {r['fs_div']}) | "
            f"전분기: {r['prev_op_profit']/1e8:,.1f}억 -> 당분기: {r['curr_op_profit']/1e8:,.1f}억 | "
            f"증가: +{r['op_profit_diff_eok']:,.1f}억 ({pct_str})"
        )


if __name__ == "__main__":
    main()
