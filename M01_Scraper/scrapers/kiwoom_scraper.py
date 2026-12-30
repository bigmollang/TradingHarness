"""Official Kiwoom Securities REST API scraper.

Official Docs: https://openapi.kiwoom.com/
Auth: KIWOOM_APP_KEY, KIWOOM_SECRET_KEY
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import (
    http_post_json,
    load_cached_token,
    load_env_file,
    require_env,
    save_cached_token,
    save_output,
)

REAL_BASE_URL = "https://api.kiwoom.com"
MOCK_BASE_URL = "https://mockapi.kiwoom.com"


def get_base_url(mock: bool) -> str:
    return MOCK_BASE_URL if mock else REAL_BASE_URL


def get_access_token(app_key: str, secret_key: str, mock: bool = False) -> str:
    """Issue or reuse a Kiwoom OAuth2 token (TR au10001)."""
    cache_name = ".cache/kiwoom_token_mock.json" if mock else ".cache/kiwoom_token_real.json"
    cached = load_cached_token(cache_name)
    if cached:
        return cached

    url = f"{get_base_url(mock)}/oauth2/token"
    data = http_post_json(
        url,
        json_body={
            "grant_type": "client_credentials",
            "appkey": app_key,
            "secretkey": secret_key,
        },
        headers={"Content-Type": "application/json;charset=UTF-8"},
    )
    token = data.get("token") or data.get("access_token")
    if not token:
        raise RuntimeError(f"Kiwoom token error: {data}")
    save_cached_token(cache_name, token, 43200)
    return token


def _call_stkinfo(
    app_key: str,
    secret_key: str,
    api_id: str,
    body: dict[str, Any],
    mock: bool = False,
) -> dict[str, Any]:
    token = get_access_token(app_key, secret_key, mock=mock)
    url = f"{get_base_url(mock)}/api/dostk/stkinfo"
    return http_post_json(
        url,
        json_body=body,
        headers={
            "Content-Type": "application/json;charset=UTF-8",
            "authorization": f"Bearer {token}",
            "api-id": api_id,
        },
    )


def fetch_stock_info(app_key: str, secret_key: str, stock_code: str, mock: bool = False) -> dict[str, Any]:
    """Fetch single-stock basic info (PER, PBR, market cap, etc.) via ka10001."""
    return _call_stkinfo(app_key, secret_key, "ka10001", {"stk_cd": stock_code}, mock=mock)


def fetch_stock_list(app_key: str, secret_key: str, market_tp: str = "0", mock: bool = False) -> dict[str, Any]:
    """Fetch stock code list by market via ka10099 (0=KOSPI, 10=KOSDAQ)."""
    return _call_stkinfo(app_key, secret_key, "ka10099", {"mrkt_tp": market_tp}, mock=mock)


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Kiwoom Securities official REST API scraper")
    parser.add_argument("--app-key", default=os.environ.get("KIWOOM_APP_KEY", ""))
    parser.add_argument("--secret-key", default=os.environ.get("KIWOOM_SECRET_KEY", ""))
    parser.add_argument("--mock", action="store_true", help="Use mockapi.kiwoom.com (모의투자)")

    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("stock-info", parents=[out_parent], help="Get single stock basic info (ka10001)")
    p_info.add_argument("--code", required=True, help="6-digit stock code (e.g. 005930)")

    p_list = sub.add_parser("stock-list", parents=[out_parent], help="Get market stock code list (ka10099)")
    p_list.add_argument("--market", default="0", help="Market type (0=KOSPI, 10=KOSDAQ)")

    args = parser.parse_args()
    app_key = args.app_key.strip() or require_env("KIWOOM_APP_KEY")
    secret_key = args.secret_key.strip() or require_env("KIWOOM_SECRET_KEY")

    if args.command == "stock-info":
        result: Any = fetch_stock_info(app_key, secret_key, args.code, mock=args.mock)
    else:
        result = fetch_stock_list(app_key, secret_key, market_tp=args.market, mock=args.mock)

    save_output(result, args.out)


if __name__ == "__main__":
    main()
