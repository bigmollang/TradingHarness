"""Unified macro & FX snapshot fetcher for M01_Scraper.

Combines free public endpoints (Frankfurter FX, Yahoo Finance rates/DXY) with
optional FRED and ECOS series when API keys are configured in .env.
"""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrapers.common import load_env_file
from scrapers.ecos_scraper import fetch_statistics
from scrapers.fred_scraper import fetch_fred_observations
from scrapers.global_market_scraper import fetch_frankfurter_fx, fetch_yahoo_chart


def _latest_yahoo_close(symbol: str, range_str: str = "1mo") -> float | None:
    try:
        bars = fetch_yahoo_chart(symbol, range_str=range_str, interval="1d")
        for bar in reversed(bars):
            val = bar.get("close")
            if val is not None:
                return float(val)
    except Exception:
        return None
    return None


def _fred_latest_two(api_key: str, series_id: str) -> list[float]:
    try:
        obs = fetch_fred_observations(api_key=api_key, series_id=series_id, limit=15, sort_order="desc")
        vals = []
        for row in obs:
            v = row.get("value")
            if v not in (None, "."):
                vals.append(float(v))
        return vals
    except Exception:
        return []


def fetch_macro_snapshot(fx_days: int = 365) -> dict[str, Any]:
    """Fetch macro indicators, rates, DXY, and USD/KRW history."""
    load_env_file(Path(__file__).resolve().parent.parent / ".env")

    end = dt.date.today()
    start = end - dt.timedelta(days=fx_days)

    fx_series: list[float] = []
    try:
        rows = fetch_frankfurter_fx("USD", ["KRW"], start.isoformat(), end.isoformat())
        for r in rows:
            val = r.get("rate") or r.get("KRW")
            if val is not None and float(val) > 0:
                fx_series.append(float(val))
    except Exception:
        fx_series = []

    dxy = _latest_yahoo_close("DX-Y.NYB", "1mo")
    us_10y = _latest_yahoo_close("^TNX", "1mo")
    us_3m = _latest_yahoo_close("^IRX", "1mo")

    fred_key = os.environ.get("FRED_API_KEY", "").strip()
    fred_data: dict[str, list[float]] = {}
    if fred_key:
        for sid in ("T10Y2Y", "DFII10", "CPIAUCSL", "INDPRO"):
            vals = _fred_latest_two(fred_key, sid)
            if vals:
                fred_data[sid] = vals

    ecos_key = os.environ.get("ECOS_API_KEY", "").strip() or "sample"
    kr_base_rate: float | None = None
    try:
        ym_end = end.strftime("%Y%m")
        ym_start = (end - dt.timedelta(days=120)).strftime("%Y%m")
        ecos_rows = fetch_statistics(ecos_key, "722Y001", "M", ym_start, ym_end, "0101000")
        if ecos_rows:
            val = ecos_rows[-1].get("DATA_VALUE")
            if val is not None:
                kr_base_rate = float(val)
    except Exception:
        kr_base_rate = None

    return {
        "as_of": end.isoformat(),
        "usd_krw_series": fx_series,
        "usd_krw_latest": fx_series[-1] if fx_series else None,
        "dxy": dxy,
        "us_10y_pct": us_10y,
        "us_3m_pct": us_3m,
        "kr_base_rate_pct": kr_base_rate,
        "fred": fred_data,
    }
