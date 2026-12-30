"""Shared utilities for official stock & macro data API scrapers (zero external dependencies)."""

from __future__ import annotations

import csv
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def load_env_file(env_path: str | Path = ".env") -> None:
    """Load key=value pairs from a .env file into os.environ if not already set.

    Falls back to the M01_Scraper project root .env when invoked from another directory.
    """
    path = Path(env_path)
    if not path.is_file() and env_path == ".env":
        fallback = Path(__file__).resolve().parent.parent / ".env"
        if fallback.is_file():
            path = fallback
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def require_env(name: str) -> str:
    """Return a required environment variable or raise a clear ValueError."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(
            f"Missing required environment variable: {name}. "
            f"Set it in your shell or in .env (see .env.example)."
        )
    return value


def _redact_url_secrets(url: str) -> str:
    """Redact sensitive query parameter values (API keys/tokens) before logging or raising errors."""
    import re
    return re.sub(r"((?:crtfc_key|serviceKey|api_key|apiKey|authKey|token)=)[^&]+", r"\1***REDACTED***", url, flags=re.IGNORECASE)


def http_request(
    url: str,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    form_body: dict[str, Any] | None = None,
    timeout: int = 20,
) -> bytes:
    """Execute an HTTP request using urllib and return raw response bytes."""
    if not url.lower().startswith(("https://", "http://")):
        raise ValueError(f"Unsupported URL scheme: {url}")
    if params:
        filtered = {k: v for k, v in params.items() if v is not None and v != ""}
        query = urllib.parse.urlencode(filtered)
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{query}"

    req_headers = {"User-Agent": "M01-Official-Scraper/1.0"}
    if headers:
        req_headers.update(headers)

    data: bytes | None = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
    elif form_body is not None:
        data = urllib.parse.urlencode(form_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method.upper())
    safe_url = _redact_url_secrets(url)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} for {safe_url}: {body[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error for {safe_url}: {exc.reason}") from exc


def http_get_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> Any:
    """Perform a GET request and parse JSON."""
    raw = http_request(url, method="GET", params=params, headers=headers, timeout=timeout)
    return json.loads(raw.decode("utf-8"))


def http_post_json(
    url: str,
    json_body: dict[str, Any] | None = None,
    form_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> Any:
    """Perform a POST request and parse JSON."""
    raw = http_request(
        url,
        method="POST",
        headers=headers,
        json_body=json_body,
        form_body=form_body,
        timeout=timeout,
    )
    return json.loads(raw.decode("utf-8"))


def save_json(data: Any, output_path: str | Path) -> Path:
    """Write JSON data with UTF-8 encoding and return the output Path."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def save_csv(rows: list[dict[str, Any]], output_path: str | Path) -> Path:
    """Write a list of dictionaries to a UTF-8 BOM CSV file (Excel-friendly)."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return path

    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def save_output(rows_or_data: Any, output_path: str | Path | None) -> None:
    """Save output as CSV (if .csv and list of dicts) or JSON, or print preview to stdout."""
    if not output_path:
        print(json.dumps(rows_or_data, ensure_ascii=False, indent=2))
        return
    path = Path(output_path).resolve()
    if ".." in Path(output_path).parts:
        raise ValueError(f"Unsafe path traversal in output path: {output_path}")
    if path.suffix.lower() == ".csv" and isinstance(rows_or_data, list):
        saved = save_csv(rows_or_data, path)
        print(f"Saved {len(rows_or_data)} rows to {saved}")
    else:
        saved = save_json(rows_or_data, path)
        print(f"Saved JSON to {saved}")


def load_cached_token(cache_path: str | Path, skew_seconds: int = 60) -> str | None:
    """Return a cached OAuth token if it exists and has not expired."""
    path = Path(cache_path)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        token = payload.get("access_token")
        expires_at = float(payload.get("expires_at", 0))
        if token and time.time() + skew_seconds < expires_at:
            return str(token)
    except (ValueError, OSError):
        return None
    return None


def save_cached_token(cache_path: str | Path, token: str, expires_in: int = 86400) -> None:
    """Persist an OAuth token with an expiration timestamp."""
    path = Path(cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "access_token": token,
        "expires_at": time.time() + max(int(expires_in), 60),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
