"""Real market data provider connecting M01_Scraper to M04_PaperTrading."""

from __future__ import annotations

import csv
import datetime as dt
import math
import random
import sys
import zlib
from dataclasses import replace
from pathlib import Path
from typing import Any

from .models import MarketBar, validate_data_origin

M04_ROOT = Path(__file__).resolve().parents[2]
M01_ROOT = M04_ROOT.parent / "M01_Scraper"


def _ensure_m01_path() -> bool:
    if M01_ROOT.exists() and str(M01_ROOT) not in sys.path:
        sys.path.insert(0, str(M01_ROOT))
    return M01_ROOT.exists()


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None and val != "" else default
    except (TypeError, ValueError):
        return default


def _load_m01_csv_bars(ticker: str, limit: int = 180) -> list[MarketBar]:
    """Load cached OHLCV bars from M01_Scraper/output if available."""
    out_dir = M01_ROOT / "output"
    if not out_dir.exists():
        return []

    clean = ticker.replace(":", "_").replace(".", "_").lower()
    candidates = sorted(out_dir.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    matched: list[Path] = [p for p in candidates if clean in p.name.lower() or "chart" in p.name.lower()]

    for path in matched:
        bars: list[MarketBar] = []
        try:
            with path.open("r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    close = _safe_float(row.get("close") or row.get("Close") or row.get("adjclose"), 0.0)
                    if close <= 0:
                        continue
                    open_p = _safe_float(row.get("open") or row.get("Open"), close)
                    high_p = _safe_float(row.get("high") or row.get("High"), max(open_p, close))
                    low_p = _safe_float(row.get("low") or row.get("Low"), min(open_p, close))
                    vol = _safe_float(row.get("volume") or row.get("Volume"), 500_000.0)
                    date_s = str(row.get("date") or row.get("Date") or row.get("timestamp") or "")[:10]
                    if not date_s:
                        continue
                    bars.append(
                        MarketBar(
                            date=date_s,
                            open=open_p,
                            high=high_p,
                            low=low_p,
                            close=close,
                            volume=max(vol, 1.0),
                            adtv=max(close * vol, 1e9),
                            data_origin="CACHE",
                        )
                    )
        except Exception:
            continue
        if len(bars) >= 30:
            return bars[-limit:]
    return []


def _fetch_m01_live_bars(ticker: str, range_str: str = "1y") -> list[MarketBar]:
    """Fetch live OHLCV bars via M01_Scraper's global_market_scraper."""
    if not _ensure_m01_path():
        return []
    try:
        from scrapers.global_market_scraper import fetch_yahoo_chart
    except Exception:
        return []

    yahoo_sym = ticker.split(":", 1)[-1]
    if ticker.startswith("KRX:") and not yahoo_sym.endswith((".KS", ".KQ")):
        yahoo_sym = f"{yahoo_sym}.KS"
    elif ticker == "SP:SPX":
        yahoo_sym = "^GSPC"

    try:
        chart_res = fetch_yahoo_chart(yahoo_sym, range_str=range_str, interval="1d")
        rows = chart_res.get("bars", []) if isinstance(chart_res, dict) else chart_res
    except Exception:
        return []

    bars: list[MarketBar] = []
    for r in rows:
        close = _safe_float(r.get("close"), 0.0)
        if close <= 0:
            continue
        open_p = _safe_float(r.get("open"), close)
        high_p = _safe_float(r.get("high"), max(open_p, close))
        low_p = _safe_float(r.get("low"), min(open_p, close))
        vol = _safe_float(r.get("volume"), 500_000.0)
        date_s = str(r.get("date") or r.get("timestamp") or "")[:10]
        if not date_s:
            continue
        bars.append(
            MarketBar(
                date=date_s,
                open=open_p,
                high=high_p,
                low=low_p,
                close=close,
                volume=max(vol, 1.0),
                adtv=max(close * vol, 1e9),
                data_origin="LIVE",
            )
        )
    return bars


def generate_calibrated_bars(
    start_price: float = 70_000.0,
    num_days: int = 120,
    annual_drift: float = 0.10,
    annual_vol: float = 0.20,
    seed: int = 42,
    base_adtv: float = 200_000_000_000.0,
    fx_rate: float = 1350.0,
    rate_pct: float = 3.25,
    cpi_yoy: float = 2.5,
    start_date: str = "2026-06-01",
    mean_reversion: float = 0.0,
) -> list[MarketBar]:
    """Generate deterministic OHLCV bars calibrated to target drift/vol/regime."""
    rng = random.Random(seed)
    dt_step = 1.0 / 252.0
    daily_mu = annual_drift * dt_step
    daily_sigma = annual_vol * math.sqrt(dt_step)

    cur_date = dt.date.fromisoformat(start_date)
    price = start_price
    anchor = start_price
    bars: list[MarketBar] = []

    for _ in range(num_days):
        while cur_date.weekday() >= 5:
            cur_date += dt.timedelta(days=1)

        reversion_pull = -mean_reversion * ((price - anchor) / anchor) if mean_reversion > 0 else 0.0
        shock = rng.gauss(0.0, 1.0)
        ret = daily_mu + reversion_pull + daily_sigma * shock
        open_p = price * (1.0 + rng.gauss(0.0, daily_sigma * 0.2))
        close_p = max(100.0, price * (1.0 + ret))
        spread = abs(rng.gauss(0.0, daily_sigma * 0.6))
        high_p = max(open_p, close_p) * (1.0 + spread)
        low_p = max(50.0, min(open_p, close_p) * (1.0 - spread))
        adtv = max(1e8, base_adtv * (1.0 + rng.uniform(-0.25, 0.35)))
        vol = max(1.0, adtv / close_p)

        bars.append(
            MarketBar(
                date=cur_date.isoformat(),
                open=round(open_p, 2),
                high=round(high_p, 2),
                low=round(low_p, 2),
                close=round(close_p, 2),
                volume=round(vol, 2),
                adtv=round(adtv, 2),
                fx_rate=round(fx_rate, 2),
                rate_pct=round(rate_pct, 2),
                cpi_yoy=round(cpi_yoy, 2),
                data_origin="SYNTHETIC",
            )
        )
        price = close_p
        cur_date += dt.timedelta(days=1)

    return bars


def fetch_m01_market_series(
    ticker: str = "KRX:005930",
    source: str = "auto",
    min_bars: int = 90,
) -> tuple[list[MarketBar], str]:
    """Supply market bars from M01_Scraper (LIVE -> CACHE -> FALLBACK).

    Returns (bars, data_origin).
    """
    if source in ("live", "auto"):
        live_bars = _fetch_m01_live_bars(ticker)
        if len(live_bars) >= min_bars:
            return live_bars, validate_data_origin("LIVE")

    if source in ("cache", "auto"):
        cached = _load_m01_csv_bars(ticker)
        if len(cached) >= min_bars:
            return cached, validate_data_origin("CACHE")

    synthetic = generate_calibrated_bars(
        start_price=72_000.0 if "KRX" in ticker else 135.0,
        num_days=max(min_bars, 120),
        annual_drift=0.12,
        annual_vol=0.22,
        seed=zlib.crc32(ticker.encode("utf-8")) % 10_000,
    )
    fallback = [replace(b, data_origin="FALLBACK") for b in synthetic]
    return fallback, validate_data_origin("FALLBACK")
