"""Official KB Securities Open API scraper.

Official Docs: https://openapi.kbsec.com/
Auth: KBSEC_APP_KEY, KBSEC_APP_SECRET, KBSEC_BASE_URL
"""

from __future__ import annotations

import argparse
import json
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


def get_access_token(base_url: str, app_key: str, app_secret: str) -> str:
    """Issue or reuse a KB Securities OAuth2 token."""
    cache_name = ".cache/kbsec_token.json"
    cached = load_cached_token(cache_name)
    if cached:
        return cached

    data = http_post_json(
        f"{base_url.rstrip('/')}/oauth2/token",
        json_body={
            "grant_type": "client_credentials",
            "appkey": app_key,
            "appsecret": app_secret,
        },
    )
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"KB Securities token error: {data}")
    save_cached_token(cache_name, token, int(data.get("expires_in", 86400)))
    return token


def fetch_domestic_price(
    base_url: str,
    app_key: str,
    app_secret: str,
    body: dict[str, Any],
) -> Any:
    """Query domestic stock current price via /api/v1/ivu10140 (TR IVU10140)."""
    token = get_access_token(base_url, app_key, app_secret)
    return http_post_json(
        f"{base_url.rstrip('/')}/api/v1/ivu10140",
        json_body=body,
        headers={
            "authorization": f"Bearer {token}",
            "appkey": app_key,
            "appsecret": app_secret,
        },
    )


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="KB Securities official Open API scraper")
    parser.add_argument("--base-url", default=os.environ.get("KBSEC_BASE_URL", ""))
    parser.add_argument("--app-key", default=os.environ.get("KBSEC_APP_KEY", ""))
    parser.add_argument("--app-secret", default=os.environ.get("KBSEC_APP_SECRET", ""))
    parser.add_argument("--body", default="{}", help="JSON request body per KB Open API portal spec")
    parser.add_argument("--out", help="Output file path (.json or .csv)")

    args = parser.parse_args()
    base_url = args.base_url.strip() or require_env("KBSEC_BASE_URL")
    app_key = args.app_key.strip() or require_env("KBSEC_APP_KEY")
    app_secret = args.app_secret.strip() or require_env("KBSEC_APP_SECRET")
    body = json.loads(args.body)

    result = fetch_domestic_price(base_url, app_key, app_secret, body)
    save_output(result, args.out)


if __name__ == "__main__":
    main()
