"""Official Toss Securities Open API scraper.

Official Docs: https://developers.tossinvest.com/docs
OpenAPI Spec: https://openapi.tossinvest.com/openapi-docs/latest/openapi.json
Auth: TOSS_CLIENT_ID, TOSS_CLIENT_SECRET (requires Allowed IP registered in Toss WTS)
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

BASE_URL = "https://openapi.tossinvest.com"


def get_access_token(client_id: str, client_secret: str) -> str:
    """Issue or reuse a Toss Invest OAuth2 access token."""
    cache_name = ".cache/toss_token.json"
    cached = load_cached_token(cache_name)
    if cached:
        return cached

    data = http_post_json(
        f"{BASE_URL}/oauth2/token",
        form_body={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        },
    )
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"Toss Invest token error: {data}")
    save_cached_token(cache_name, token, int(data.get("expires_in", 86400)))
    return token


def fetch_market_endpoint(
    client_id: str,
    client_secret: str,
    endpoint_path: str,
    params: dict[str, Any] | None = None,
) -> Any:
    """Query a Toss Invest market data GET endpoint."""
    token = get_access_token(client_id, client_secret)
    url = f"{BASE_URL}{endpoint_path}"
    return http_get_json(
        url,
        params=params,
        headers={"Authorization": f"Bearer {token}"},
    )


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="Toss Securities official Open API scraper")
    parser.add_argument("--client-id", default=os.environ.get("TOSS_CLIENT_ID", ""))
    parser.add_argument("--client-secret", default=os.environ.get("TOSS_CLIENT_SECRET", ""))

    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", help="Output file path (.json or .csv)")

    sub = parser.add_subparsers(dest="command", required=True)

    for cmd, desc in [
        ("price", "Query prices (/api/v1/prices)"),
        ("orderbook", "Query orderbook (/api/v1/orderbook)"),
        ("trades", "Query recent trades (/api/v1/trades)"),
    ]:
        p = sub.add_parser(cmd, parents=[out_parent], help=desc)
        p.add_argument("--symbol", required=True, help="Stock symbol/code (per Toss OpenAPI docs)")

    args = parser.parse_args()
    client_id = args.client_id.strip() or require_env("TOSS_CLIENT_ID")
    client_secret = args.client_secret.strip() or require_env("TOSS_CLIENT_SECRET")

    path_map = {
        "price": "/api/v1/prices",
        "orderbook": "/api/v1/orderbook",
        "trades": "/api/v1/trades",
    }
    param_key = "symbols" if args.command == "price" else "symbol"
    result = fetch_market_endpoint(
        client_id,
        client_secret,
        path_map[args.command],
        params={param_key: args.symbol},
    )
    save_output(result, args.out)


if __name__ == "__main__":
    main()
