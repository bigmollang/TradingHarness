"""Official Korea Investment & Securities (KIS Developers) REST API scraper.

Official Docs: https://apiportal.koreainvestment.com/
GitHub: https://github.com/koreainvestment/open-trading-api
Auth: KIS_APP_KEY, KIS_APP_SECRET
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import (
    http_get_json,
    http_post_json,
    load_cached_token,
    load_env_file,
    require_env,
    save_cached_token,
    save_output,
)

REAL_BASE_URL = "https://openapi.koreainvestment.com:9443"
VTS_BASE_URL = "https://openapivts.koreainvestment.com:29443"


def get_base_url(paper: bool) -> str:
    return VTS_BASE_URL if paper else REAL_BASE_URL


def get_access_token(app_key: str, app_secret: str, paper: bool = False) -> str:
    """Issue or reuse a cached 24h KIS OAuth2 access token."""
    cache_name = ".cache/kis_token_vts.json" if paper else ".cache/kis_token_real.json"
    cached = load_cached_token(cache_name)
    if cached:
        return cached

    url = f"{get_base_url(paper)}/oauth2/tokenP"
    data = http_post_json(
        url,
        json_body={
            "grant_type": "client_credentials",
            "appkey": app_key,
            "appsecret": app_secret,
        },
    )
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"KIS token error: {data}")
    save_cached_token(cache_name, token, int(data.get("expires_in", 86400)))
    return token


def _kis_headers(token: str, app_key: str, app_secret: str, tr_id: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json; charset=utf-8",
        "authorization": f"Bearer {token}",
        "appkey": app_key,
        "appsecret": app_secret,
        "tr_id": tr_id,
    }


def fetch_current_price(
    app_key: str,
    app_secret: str,
    stock_code: str,
    paper: bool = False,
) -> dict[str, Any]:
    """Fetch domestic stock current price via inquire-price (FHKST01010100)."""
    token = get_access_token(app_key, app_secret, paper=paper)
    url = f"{get_base_url(paper)}/uapi/domestic-stock/v1/quotations/inquire-price"
    data = http_get_json(
        url,
        headers=_kis_headers(token, app_key, app_secret, "FHKST01010100"),
        params={
            "fid_cond_mrkt_div_code": "J",
            "fid_input_iscd": stock_code,
        },
    )
    if data.get("rt_cd") != "0":
        raise RuntimeError(f"KIS API error [{data.get('msg_cd')}]: {data.get('msg1')}")
    return data.get("output", {})


def fetch_daily_chart(
    app_key: str,
    app_secret: str,
    stock_code: str,
    start_date: str,
    end_date: str,
    period: str = "D",
    paper: bool = False,
) -> list[dict[str, Any]]:
    """Fetch domestic stock OHLCV chart data via inquire-daily-itemchartprice (FHKST03010100)."""
    token = get_access_token(app_key, app_secret, paper=paper)
    url = f"{get_base_url(paper)}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice"
    data = http_get_json(
        url,
        headers=_kis_headers(token, app_key, app_secret, "FHKST03010100"),
        params={
            "fid_cond_mrkt_div_code": "J",
            "fid_input_iscd": stock_code,
            "fid_input_date_1": start_date,
            "fid_input_date_2": end_date,
            "fid_period_div_code": period,
            "fid_org_adj_prc": "0",
        },
    )
    if data.get("rt_cd") != "0":
        raise RuntimeError(f"KIS API error [{data.get('msg_cd')}]: {data.get('msg1')}")
    return data.get("output2", [])


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="KIS Developers official REST API scraper")
    parser.add_argument("--app-key", default=os.environ.get("KIS_APP_KEY", ""))
    parser.add_argument("--app-secret", default=os.environ.get("KIS_APP_SECRET", ""))
    parser.add_argument("--paper", action="store_true", help="Use paper trading (모의투자) endpoint")

    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_price = sub.add_parser("price", parents=[out_parent], help="Get current stock price")
    p_price.add_argument("--code", required=True, help="6-digit stock code (e.g. 005930)")

    p_daily = sub.add_parser("daily", parents=[out_parent], help="Get historical OHLCV chart prices")
    p_daily.add_argument("--code", required=True, help="6-digit stock code (e.g. 005930)")
    p_daily.add_argument("--start-date", required=True, help="Start date YYYYMMDD")
    p_daily.add_argument("--end-date", required=True, help="End date YYYYMMDD")
    p_daily.add_argument("--period", default="D", choices=["D", "W", "M", "Y"])

    args = parser.parse_args()
    app_key = args.app_key.strip() or require_env("KIS_APP_KEY")
    app_secret = args.app_secret.strip() or require_env("KIS_APP_SECRET")

    if args.command == "price":
        result: Any = fetch_current_price(app_key, app_secret, args.code, paper=args.paper)
    else:
        result = fetch_daily_chart(
            app_key,
            app_secret,
            args.code,
            start_date=args.start_date,
            end_date=args.end_date,
            period=args.period,
            paper=args.paper,
        )

    save_output(result, args.out)


if __name__ == "__main__":
    main()
