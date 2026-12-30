"""Official NH Investment & Securities (NAMUH PLUG) Open API scraper.

Official Docs: https://www.nhplug.com/
GitHub SDK: https://github.com/PLUG-OpenAPI/nhplug-sdk
Auth: NHPLUG_APP_KEY, NHPLUG_APP_SECRET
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
    http_get_json,
    http_post_json,
    load_cached_token,
    load_env_file,
    require_env,
    save_cached_token,
    save_output,
)

REAL_BASE_URL = "https://api.nhplug.com:8443"
MOCK_BASE_URL = "https://moapi.nhplug.com:8443"


def get_access_token(app_key: str, app_secret: str) -> str:
    """Issue or reuse an NH PLUG OAuth2 token (always issued from production auth endpoint)."""
    cache_name = ".cache/nhplug_token.json"
    cached = load_cached_token(cache_name)
    if cached:
        return cached

    data = http_post_json(
        f"{REAL_BASE_URL}/oauth2/token",
        form_body={
            "grant_type": "client_credentials",
            "appkey": app_key,
            "appsecretkey": app_secret,
            "scope": "oob",
        },
    )
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"NH PLUG token error: {data}")
    save_cached_token(cache_name, token, int(data.get("expires_in", 86400)))
    return token


def fetch_quote(
    app_key: str,
    app_secret: str,
    endpoint_path: str,
    params: dict[str, Any] | None = None,
    mock: bool = False,
) -> Any:
    """Call an NH PLUG REST quote endpoint (e.g. /krstock/quote/v1/...)."""
    token = get_access_token(app_key, app_secret)
    base = MOCK_BASE_URL if mock else REAL_BASE_URL
    path = endpoint_path if endpoint_path.startswith("/") else f"/{endpoint_path}"
    return http_get_json(
        f"{base}{path}",
        params=params,
        headers={
            "Authorization": f"Bearer {token}",
            "appkey": app_key,
            "appsecret": app_secret,
        },
    )


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(description="NH Investment PLUG official REST API scraper")
    parser.add_argument("--app-key", default=os.environ.get("NHPLUG_APP_KEY", ""))
    parser.add_argument("--app-secret", default=os.environ.get("NHPLUG_APP_SECRET", ""))
    parser.add_argument("--mock", action="store_true", help="Use mock server moapi.nhplug.com:8443")
    parser.add_argument("--path", required=True, help="API path (e.g. /krstock/quote/v1/price)")
    parser.add_argument("--params", default="{}", help="JSON string of query parameters")
    parser.add_argument("--out", help="Output file path (.json or .csv)")

    args = parser.parse_args()
    app_key = args.app_key.strip() or require_env("NHPLUG_APP_KEY")
    app_secret = args.app_secret.strip() or require_env("NHPLUG_APP_SECRET")
    params = json.loads(args.params)

    result = fetch_quote(app_key, app_secret, args.path, params=params, mock=args.mock)
    save_output(result, args.out)


if __name__ == "__main__":
    main()
