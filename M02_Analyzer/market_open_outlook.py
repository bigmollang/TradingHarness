"""Daily market-open outlook generator for all 7 tradable markets in M02_Analyzer.

Forecasts expected intraday flow at market open for:
  korea (^KS11), america (^GSPC), japan (^N225), hongkong (^HSI),
  china (000001.SS), uk (^FTSE), germany (^GDAXI)

Combines:
  - M01_Scraper benchmark index momentum & realized volatility (Yahoo Chart)
  - M01_Scraper recent market headline news (Google News RSS)
  - M02_Analyzer SM05 macro regime & FX tactical context
  - M02_Analyzer SM01 geopolitical/diplomatic stability & policy summary
  - M02_Analyzer daily_discovery.json internal candidate trend averages

Persists JSON (`M02_Analyzer/reports/market_open_outlook.json`) for M03_Strategy
and M04_PaperTrading, plus a readable Markdown report via report_manager.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

M02_ROOT = Path(__file__).resolve().parent
M01_ROOT = M02_ROOT.parent / "M01_Scraper"
REPORTS_DIR = M02_ROOT / "reports"
LATEST_OUTLOOK_PATH = REPORTS_DIR / "market_open_outlook.json"
KST = timezone(timedelta(hours=9), name="KST")

for _p in (M02_ROOT, M01_ROOT):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

MARKET_BENCHMARKS: dict[str, dict[str, Any]] = {
    "korea": {"symbol": "^KS11", "index_name": "KOSPI", "open_kst": "09:00", "close_kst": "15:30", "news_query": "KOSPI 코스피 증시 전망"},
    "america": {"symbol": "^GSPC", "index_name": "S&P 500", "open_kst": "23:30", "close_kst": "06:00", "news_query": "S&P 500 stock market outlook today"},
    "japan": {"symbol": "^N225", "index_name": "Nikkei 225", "open_kst": "09:00", "close_kst": "15:30", "news_query": "Nikkei 225 Japan stock market today"},
    "hongkong": {"symbol": "^HSI", "index_name": "Hang Seng", "open_kst": "10:30", "close_kst": "17:00", "news_query": "Hang Seng Hong Kong stocks today"},
    "china": {"symbol": "000001.SS", "index_name": "SSE Composite", "open_kst": "10:30", "close_kst": "16:00", "news_query": "China stock market CSI Shanghai today"},
    "uk": {"symbol": "^FTSE", "index_name": "FTSE 100", "open_kst": "17:00", "close_kst": "01:30", "news_query": "FTSE 100 UK stock market today"},
    "germany": {"symbol": "^GDAXI", "index_name": "DAX", "open_kst": "17:00", "close_kst": "01:30", "news_query": "DAX Germany stock market today"},
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _fetch_index_stats(symbol: str) -> dict[str, Any]:
    """Fetch recent index bars and compute 1d/5d/20d returns & 20d realized vol."""
    from scrapers.global_market_scraper import fetch_yahoo_chart

    try:
        raw = fetch_yahoo_chart(symbol, range_str="3mo", interval="1d")
        bars = raw.get("bars", []) if isinstance(raw, dict) else list(raw)
        closes = [_safe_float(b.get("close")) for b in bars if _safe_float(b.get("close")) > 0]
        if len(closes) < 2:
            return {"ok": False, "last_close": closes[-1] if closes else None}
        last_c = closes[-1]
        ret_1d = ((last_c / closes[-2]) - 1.0) * 100.0
        ret_5d = ((last_c / closes[-6]) - 1.0) * 100.0 if len(closes) >= 6 else ret_1d
        ret_20d = ((last_c / closes[-21]) - 1.0) * 100.0 if len(closes) >= 21 else ret_5d
        # Daily return std (20d)
        window = closes[-21:] if len(closes) >= 21 else closes
        daily_rets = [((window[i] / window[i - 1]) - 1.0) * 100.0 for i in range(1, len(window))]
        mean_r = sum(daily_rets) / len(daily_rets)
        var_r = sum((r - mean_r) ** 2 for r in daily_rets) / max(1, len(daily_rets))
        daily_vol = var_r ** 0.5
        return {
            "ok": True,
            "last_close": round(last_c, 2),
            "ret_1d_pct": round(ret_1d, 2),
            "ret_5d_pct": round(ret_5d, 2),
            "ret_20d_pct": round(ret_20d, 2),
            "daily_vol_pct": round(daily_vol, 2),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _fetch_market_headlines(query: str, limit: int = 3) -> list[str]:
    from scrapers.google_news_rss_scraper import fetch_google_news_rss

    try:
        arts = fetch_google_news_rss(query, limit=limit)
        return [str(a.get("title", "")).strip() for a in arts if a.get("title")]
    except Exception:
        return []


def _load_calibration() -> dict[str, Any]:
    cal_path = M02_ROOT / "memory" / "outlook_calibration.json"
    if not cal_path.exists():
        return {"bull_threshold": 1.2, "bear_threshold": -1.2, "vol_multiplier": 1.1, "bias_by_market": {}}
    try:
        return json.loads(cal_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"bull_threshold": 1.2, "bear_threshold": -1.2, "vol_multiplier": 1.1, "bias_by_market": {}}


def _classify_market_flow(
    idx_stats: dict[str, Any],
    macro_label: str,
    geo_score: float,
    avg_cand_price_trend: float,
    market: str = "",
    calibration: dict[str, Any] | None = None,
) -> tuple[str, str, str, str]:
    """Return (outlook_label, outlook_ko, recommended_regime, strategy_guidance)."""
    cal = calibration or {}
    bull_th = _safe_float(cal.get("bull_threshold"), 1.2)
    bear_th = _safe_float(cal.get("bear_threshold"), -1.2)
    mkt_bias = _safe_float(cal.get("bias_by_market", {}).get(market), 0.0)

    ret_1d = _safe_float(idx_stats.get("ret_1d_pct"))
    ret_5d = _safe_float(idx_stats.get("ret_5d_pct"))
    ret_20d = _safe_float(idx_stats.get("ret_20d_pct"))
    vol = _safe_float(idx_stats.get("daily_vol_pct"), 1.0)

    # Composite directional score + self-improved market bias
    score = mkt_bias
    score += ret_1d * 0.4 + ret_5d * 0.35 + ret_20d * 0.15
    if macro_label == "EXPANSION_RISK_ON":
        score += 1.0
    elif macro_label == "SLOWDOWN_DEFENSIVE":
        score -= 1.2
    elif macro_label == "INFLATION_TIGHTENING":
        score -= 0.7

    if geo_score >= 78.0:
        score += 0.4
    elif geo_score < 68.0:
        score -= 0.6

    score += (avg_cand_price_trend - 50.0) * 0.03

    if vol >= 1.8:
        return (
            "VOLATILE_CHOP",
            "변동성 확대 (양방향 출렁임)",
            "HIGH_VOL",
            "포지션 비중 축소 및 변동성 타겟팅·분할 진입 적용",
        )
    if score >= bull_th:
        return (
            "BULLISH",
            "강세 우위 (상승 출발·추세 지속 예상)",
            "BULL",
            "추세 추종·모멘텀 전략(SM01/SM04) 비중 확대, 눌림목 분할 매수",
        )
    if score <= bear_th:
        return (
            "CAUTIOUS_BEAR",
            "약세 경계 (하방 압력·방어 필요)",
            "BEAR",
            "현금 비중 확대 및 인버스/배당·방어(SM01 S2M02/SM05) 우선",
        )
    return (
        "NEUTRAL_MIXED",
        "보합·혼조 (종목별 차별화 장세)",
        "SIDEWAYS",
        "지수 추종보다 SM03/SM06 알파·실적 가속 종목 선별 매매",
    )


def load_latest_outlook(
    outlook_path: Path | None = None,
    max_age_days: int = 1,
    today: date | None = None,
) -> dict[str, Any] | None:
    """Load the latest M02 market open outlook JSON if within max_age_days."""
    target = outlook_path or LATEST_OUTLOOK_PATH
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    gen_date_str = str(data.get("generated_date", "")).strip()
    if not gen_date_str:
        return None
    try:
        gen_date = date.fromisoformat(gen_date_str)
    except ValueError:
        return None
    ref_today = today or datetime.now(KST).date()
    if (ref_today - gen_date).days > max_age_days:
        return None
    return data


def generate_market_open_outlook(
    markets: tuple[str, ...] | None = None,
    force: bool = False,
    outlook_path: Path | None = None,
    save_markdown: bool = True,
) -> dict[str, Any]:
    """Generate opening-bell market flow outlook for all tradable global markets."""
    target_path = outlook_path or LATEST_OUTLOOK_PATH
    now_kst = datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")

    if not force:
        existing = load_latest_outlook(outlook_path=target_path, max_age_days=0)
        if existing and existing.get("generated_date") == today_str:
            return {**existing, "cached_today": True}

    from daily_discovery import _load_geopolitical_context, _load_macro_context, load_latest_discovery
    from reports.report_manager import save_market_open_outlook_report

    target_markets = markets or tuple(MARKET_BENCHMARKS.keys())
    macro_ctx = _load_macro_context()
    geo_ctx = _load_geopolitical_context(target_markets)
    calibration = _load_calibration()
    vol_mult = _safe_float(calibration.get("vol_multiplier"), 1.1)
    disc = load_latest_discovery(max_age_days=1) or {}
    disc_markets = disc.get("markets", {})
    macro_label = macro_ctx.get("regime_label", "BALANCED_TRANSITION")

    outlooks: dict[str, dict[str, Any]] = {}
    for mkt in target_markets:
        meta = MARKET_BENCHMARKS[mkt]
        idx_stats = _fetch_index_stats(meta["symbol"])
        headlines = _fetch_market_headlines(meta["news_query"], limit=3)

        cands = disc_markets.get(mkt, [])
        avg_pt = (
            round(sum(_safe_float(c.get("price_trend_score"), 50.0) for c in cands) / len(cands), 1)
            if cands else 50.0
        )
        geo_info = geo_ctx.get(mkt, {})
        geo_score = _safe_float(geo_info.get("geopolitical_score"), 72.0)

        outlook_code, outlook_ko, rec_regime, guidance = _classify_market_flow(
            idx_stats=idx_stats,
            macro_label=macro_label,
            geo_score=geo_score,
            avg_cand_price_trend=avg_pt,
            market=mkt,
            calibration=calibration,
        )
        daily_vol = _safe_float(idx_stats.get("daily_vol_pct"), 1.0)
        exp_range = f"±{max(0.5, round(daily_vol * vol_mult, 1))}%"

        drivers: list[str] = []
        if idx_stats.get("ok"):
            drivers.append(
                f"{meta['index_name']} 전일 {idx_stats['ret_1d_pct']:+.2f}% · "
                f"5일 {idx_stats['ret_5d_pct']:+.2f}% · 20일 {idx_stats['ret_20d_pct']:+.2f}%"
            )
        drivers.append(f"거시 레짐 `{macro_label}` · 국가 지정학 점수 `{geo_score:.1f}`")
        if cands:
            drivers.append(f"당일 발굴 후보({len(cands)}개) 평균 단기 추세 `{avg_pt:.1f}점`")

        outlooks[mkt] = {
            "market": mkt,
            "index_symbol": meta["symbol"],
            "index_name": meta["index_name"],
            "open_kst": meta["open_kst"],
            "close_kst": meta["close_kst"],
            "outlook": outlook_code,
            "outlook_ko": outlook_ko,
            "expected_range_pct": exp_range,
            "recommended_regime": rec_regime,
            "strategy_guidance": guidance,
            "index_stats": idx_stats,
            "geo_score": geo_score,
            "avg_candidate_price_trend": avg_pt,
            "key_drivers": drivers,
            "headlines": headlines,
        }

    # Global consensus regime for M04/M03 fallback
    regime_counts: dict[str, int] = {}
    for info in outlooks.values():
        r = info["recommended_regime"]
        regime_counts[r] = regime_counts.get(r, 0) + 1
    global_regime = max(regime_counts.items(), key=lambda x: x[1])[0] if regime_counts else "SIDEWAYS"

    payload: dict[str, Any] = {
        "module": "M02_Analyzer.market_open_outlook",
        "generated_at": now_kst.isoformat(timespec="seconds"),
        "generated_date": today_str,
        "data_origin": "LIVE" if any(o["index_stats"].get("ok") for o in outlooks.values()) else "FALLBACK",
        "global_recommended_regime": global_regime,
        "macro_context": macro_ctx,
        "markets": outlooks,
        "cached_today": False,
    }

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    dated_path = target_path.parent / today_str / f"market_open_outlook_{today_str}.json"
    dated_path.parent.mkdir(parents=True, exist_ok=True)
    dated_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if save_markdown:
        md_path = save_market_open_outlook_report(payload)
        payload["markdown_report"] = str(md_path)

    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="M02_Analyzer Global Market-Open Outlook Generator")
    parser.add_argument("--markets", nargs="+", default=list(MARKET_BENCHMARKS.keys()), choices=list(MARKET_BENCHMARKS.keys()))
    parser.add_argument("--force", action="store_true", help="Regenerate even if today's outlook already exists")
    parser.add_argument("--no-markdown", action="store_true", help="Skip generating Markdown report")
    args = parser.parse_args()

    res = generate_market_open_outlook(
        markets=tuple(args.markets),
        force=args.force,
        save_markdown=not args.no_markdown,
    )
    print(json.dumps({
        "generated_date": res["generated_date"],
        "data_origin": res["data_origin"],
        "global_recommended_regime": res["global_recommended_regime"],
        "summary": {m: f"{v['outlook']} ({v['recommended_regime']}, {v['expected_range_pct']})" for m, v in res["markets"].items()},
        "markdown_report": res.get("markdown_report"),
        "cached_today": res.get("cached_today", False),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
