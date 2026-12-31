"""Post-close evaluation & self-improvement engine for M02_Analyzer market-open outlooks.

Compares each market's opening outlook (`market_open_outlook.json`) against actual
closing performance from M01_Scraper.

Key invariants:
  - An intraday shock is defined by **intraday breaking news/event catalysts**
    (NOT merely wide price range/volatility alone).
  - Pure volatility misses without intraday news triggers remain normal misses
    and drive calibration self-improvement.
  - Intraday news-driven shocks are excluded from threshold/bias self-improvement,
    **but root-cause analysis (headlines, category, SM06/AI review prompt) is
    always performed and recorded in the evaluation report.**
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

M02_ROOT = Path(__file__).resolve().parent
M01_ROOT = M02_ROOT.parent / "M01_Scraper"
REPORTS_DIR = M02_ROOT / "reports"
MEMORY_DIR = M02_ROOT / "memory"
CALIBRATION_PATH = MEMORY_DIR / "outlook_calibration.json"
EVAL_HISTORY_PATH = MEMORY_DIR / "outlook_eval_history.json"
LATEST_EVAL_PATH = REPORTS_DIR / "outlook_evaluation_latest.json"
KST = timezone(timedelta(hours=9), name="KST")

SHOCK_NEWS_KEYWORDS: dict[str, tuple[str, ...]] = {
    "거시/금리": ("fed", "fomc", "rate", "inflation", "cpi", "boj", "ecb", "bok", "금리", "연준", "물가", "긴축", "인하", "인상"),
    "지정학/외교": ("war", "missile", "attack", "sanction", "conflict", "election", "전쟁", "공습", "제재", "탄핵", "계엄", "외교", "지정학"),
    "관세/무역": ("tariff", "trade war", "embargo", "export control", "관세", "무역전쟁", "수출규제", "보복"),
    "시장충격/속보": ("breaking", "plunge", "surge", "halt", "circuit breaker", "crash", "sell-off", "속보", "급락", "폭락", "서킷브레이커", "사이드카"),
    "기업/산업쇼크": ("earnings shock", "guidance cut", "bankruptcy", "recall", "downgrade", "어닝쇼크", "파산", "하향", "중단"),
}

MARKET_SHOCK_QUERIES: dict[str, str] = {
    "korea": "코스피 급락 OR 급등 OR 속보 OR 금리 OR 관세",
    "america": "S&P 500 breaking news plunge surge Fed tariff",
    "japan": "Nikkei 225 breaking news BOJ plunge surge",
    "hongkong": "Hang Seng breaking news China tariff plunge surge",
    "china": "China stock market breaking news stimulus tariff plunge",
    "uk": "FTSE 100 breaking news BOE plunge surge",
    "germany": "DAX breaking news ECB tariff plunge surge",
}

for _p in (M02_ROOT, M01_ROOT):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

DEFAULT_CALIBRATION: dict[str, Any] = {
    "version": "1.0.0",
    "bull_threshold": 1.2,
    "bear_threshold": -1.2,
    "vol_multiplier": 1.1,
    "bias_by_market": {},
    "updated_at": "",
    "last_adjustment_notes": [],
}


def load_calibration(path: Path | None = None) -> dict[str, Any]:
    target = path or CALIBRATION_PATH
    if not target.exists():
        return dict(DEFAULT_CALIBRATION)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        merged = dict(DEFAULT_CALIBRATION)
        merged.update(data)
        merged["bias_by_market"] = dict(data.get("bias_by_market", {}))
        return merged
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_CALIBRATION)


def _parse_expected_range(text: str) -> float:
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", str(text))
    return float(m.group(1)) if m else 1.2


def _fetch_actual_day_result(symbol: str) -> dict[str, Any]:
    """Fetch latest daily bar and compute close-to-close return & intraday high-low range."""
    from scrapers.global_market_scraper import fetch_yahoo_chart

    try:
        raw = fetch_yahoo_chart(symbol, range_str="5d", interval="1d")
        bars = raw.get("bars", []) if isinstance(raw, dict) else list(raw)
        valid = [b for b in bars if float(b.get("close") or 0) > 0]
        if len(valid) < 2:
            return {"ok": False, "error": "Insufficient bars"}
        prev_c = float(valid[-2]["close"])
        last = valid[-1]
        close_c = float(last["close"])
        high_c = float(last.get("high") or close_c)
        low_c = float(last.get("low") or close_c)
        ret_pct = ((close_c / prev_c) - 1.0) * 100.0
        range_pct = ((high_c - low_c) / prev_c) * 100.0
        return {
            "ok": True,
            "prev_close": round(prev_c, 2),
            "close": round(close_c, 2),
            "actual_ret_pct": round(ret_pct, 2),
            "actual_range_pct": round(range_pct, 2),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _analyze_intraday_news_shock(
    market: str,
    actual_ret: float,
    actual_range: float,
    expected_range: float,
    news_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Detect intraday news-driven shock and perform structured root-cause analysis."""
    articles: list[dict[str, Any]] = []
    if news_items is not None:
        articles = news_items
    else:
        try:
            from scrapers.google_news_rss_scraper import fetch_google_news_rss

            query = MARKET_SHOCK_QUERIES.get(market, f"{market} stock market breaking news")
            articles = fetch_google_news_rss(query, limit=5)
        except Exception:
            articles = []

    matched_articles: list[dict[str, Any]] = []
    matched_categories: list[str] = []
    for art in articles:
        title = str(art.get("title", "")).strip()
        summary = str(art.get("summary", "")).strip()
        hay = f"{title} {summary}".lower()
        hits: list[str] = []
        for cat, kws in SHOCK_NEWS_KEYWORDS.items():
            if any(k.lower() in hay for k in kws):
                hits.append(cat)
                if cat not in matched_categories:
                    matched_categories.append(cat)
        if hits:
            matched_articles.append({
                "title": title,
                "published": art.get("published", ""),
                "link": art.get("link", ""),
                "categories": hits,
            })

    # A shock is ONLY classified when breaking intraday news catalysts exist alongside material move/miss
    material_move = (abs(actual_ret) >= max(0.8, expected_range * 0.8)) or (actual_range >= max(1.2, expected_range))
    is_news_shock = bool(matched_articles) and material_move

    if is_news_shock:
        cat_str = ", ".join(matched_categories)
        root_cause = (
            f"장중 뉴스 촉매({cat_str})에 따른 변동 확인 (수익률 {actual_ret:+.2f}%, 변동폭 {actual_range:.2f}%): "
            f"대표 기사 '{matched_articles[0]['title']}'"
        )
    elif matched_articles:
        root_cause = (
            f"관련 뉴스({', '.join(matched_categories)})는 존재하나 가격 충격이 제한적임(정상 장세 편입)."
        )
    elif material_move:
        root_cause = (
            f"변동폭({actual_range:.2f}%)은 컸으나 뚜렷한 장중 돌발 뉴스가 확인되지 않음 — 모델 오차로 간주해 자가개선 대상에 포함."
        )
    else:
        root_cause = "특이 뉴스 촉매 없음 (정상 장세)."

    return {
        "is_intraday_news_shock": is_news_shock,
        "categories": matched_categories,
        "matched_articles": matched_articles[:5],
        "root_cause_analysis": root_cause,
        "ai_review_required": is_news_shock,
        "ai_review_prompt": (
            f"Analyze the root cause and second-order market impact of the intraday news shock in '{market}' "
            f"({actual_ret:+.2f}%): {[a['title'] for a in matched_articles[:3]]}"
            if is_news_shock else ""
        ),
    }


def evaluate_and_improve(
    outlook_data: dict[str, Any] | None = None,
    actuals_override: dict[str, dict[str, Any]] | None = None,
    news_override: dict[str, list[dict[str, Any]]] | None = None,
    calibration_path: Path | None = None,
    save_markdown: bool = True,
) -> dict[str, Any]:
    """Evaluate market-open outlooks vs actual closes and self-improve (excluding news-driven shocks only)."""
    from market_open_outlook import load_latest_outlook
    from reports.report_manager import save_outlook_evaluation_report

    outlook = outlook_data or load_latest_outlook(max_age_days=2)
    if not outlook:
        return {"status": "no_outlook_found", "message": "No recent market_open_outlook.json available."}

    cal_path = calibration_path or CALIBRATION_PATH
    cal = load_calibration(cal_path)
    target_date = str(outlook.get("generated_date") or datetime.now(KST).strftime("%Y-%m-%d"))
    markets = outlook.get("markets", {})

    results: dict[str, dict[str, Any]] = {}
    hits = 0
    misses = 0
    shocks_excluded = 0
    adjustments: list[str] = []

    for mkt, info in markets.items():
        predicted = str(info.get("outlook", "NEUTRAL_MIXED"))
        exp_range = _parse_expected_range(info.get("expected_range_pct", "±1.2%"))
        sym = str(info.get("index_symbol", ""))

        if actuals_override and mkt in actuals_override:
            actual = dict(actuals_override[mkt])
            actual.setdefault("ok", True)
        else:
            actual = _fetch_actual_day_result(sym)

        if not actual.get("ok"):
            results[mkt] = {
                "market": mkt,
                "predicted": predicted,
                "expected_range_pct": exp_range,
                "status": "DATA_UNAVAILABLE",
                "is_intraday_shock": False,
                "excluded_from_improvement": True,
                "actual": actual,
            }
            continue

        ret = float(actual["actual_ret_pct"])
        rng = float(actual["actual_range_pct"])

        # Detect intraday NEWS-driven shock (NOT mere volatility width alone) + always run root-cause analysis
        shock_info = _analyze_intraday_news_shock(
            market=mkt,
            actual_ret=ret,
            actual_range=rng,
            expected_range=exp_range,
            news_items=(news_override or {}).get(mkt) if news_override is not None else None,
        )
        is_shock = bool(shock_info["is_intraday_news_shock"])

        if predicted == "BULLISH":
            is_hit = ret >= 0.15
        elif predicted == "CAUTIOUS_BEAR":
            is_hit = ret <= -0.15
        elif predicted == "VOLATILE_CHOP":
            is_hit = rng >= exp_range * 0.7
        else:  # NEUTRAL_MIXED
            is_hit = abs(ret) <= max(exp_range, 0.8)

        if is_shock:
            status = "NEWS_SHOCK_EXCLUDED"
            shocks_excluded += 1
        elif is_hit:
            status = "HIT"
            hits += 1
        else:
            status = "MISS"
            misses += 1
            # Apply small bounded self-improvement on all non-news-shock misses (including pure volatility misses)
            bias_map = cal.setdefault("bias_by_market", {})
            prev_bias = float(bias_map.get(mkt, 0.0))

            if predicted == "BULLISH" and ret < 0:
                cal["bull_threshold"] = round(min(2.4, float(cal["bull_threshold"]) + 0.08), 3)
                bias_map[mkt] = round(max(-0.3, prev_bias - 0.05), 3)
                adjustments.append(f"`{mkt}` 강세 오탐({ret:+.2f}%): `bull_threshold` 상향 및 편향 하향 보정")
            elif predicted == "CAUTIOUS_BEAR" and ret > 0:
                cal["bear_threshold"] = round(max(-2.4, float(cal["bear_threshold"]) - 0.08), 3)
                bias_map[mkt] = round(min(0.3, prev_bias + 0.05), 3)
                adjustments.append(f"`{mkt}` 약세 오탐({ret:+.2f}%): `bear_threshold` 하향 및 편향 상향 보정")
            elif predicted == "NEUTRAL_MIXED" and abs(ret) > exp_range:
                cal["vol_multiplier"] = round(min(1.8, float(cal["vol_multiplier"]) + 0.05), 3)
                adjustments.append(f"`{mkt}` 예상 등락폭 초과({ret:+.2f}% vs ±{exp_range:.1f}%): `vol_multiplier` 상향")
            elif predicted == "VOLATILE_CHOP" and rng < exp_range * 0.7:
                cal["vol_multiplier"] = round(max(0.8, float(cal["vol_multiplier"]) - 0.04), 3)
                adjustments.append(f"`{mkt}` 변동성 과대예상({rng:.2f}%): `vol_multiplier` 하향")

        results[mkt] = {
            "market": mkt,
            "index_symbol": sym,
            "predicted": predicted,
            "expected_range_pct": exp_range,
            "actual_ret_pct": ret,
            "actual_range_pct": rng,
            "status": status,
            "is_intraday_shock": is_shock,
            "shock_categories": shock_info["categories"],
            "root_cause_analysis": shock_info["root_cause_analysis"],
            "matched_news": shock_info["matched_articles"],
            "ai_review_required": shock_info["ai_review_required"],
            "ai_review_prompt": shock_info["ai_review_prompt"],
            "excluded_from_improvement": is_shock,
        }

    # Persist updated calibration if any non-shock miss triggered adjustment
    if adjustments:
        cal["updated_at"] = datetime.now(KST).isoformat(timespec="seconds")
        cal["last_adjustment_notes"] = adjustments
        cal_path.parent.mkdir(parents=True, exist_ok=True)
        cal_path.write_text(json.dumps(cal, ensure_ascii=False, indent=2), encoding="utf-8")

    non_shock_total = hits + misses
    hit_rate_pct = round((hits / non_shock_total) * 100.0, 1) if non_shock_total > 0 else None

    payload: dict[str, Any] = {
        "module": "M02_Analyzer.outlook_evaluator",
        "evaluated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "target_date": target_date,
        "summary": {
            "hits": hits,
            "misses": misses,
            "shocks_excluded": shocks_excluded,
            "non_shock_hit_rate_pct": hit_rate_pct,
        },
        "self_improvement_applied": bool(adjustments),
        "adjustments": adjustments,
        "calibration_after": cal,
        "markets": results,
    }

    LATEST_EVAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    LATEST_EVAL_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    dated_json = REPORTS_DIR / target_date / f"outlook_evaluation_{target_date}.json"
    dated_json.parent.mkdir(parents=True, exist_ok=True)
    dated_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if save_markdown:
        md_path = save_outlook_evaluation_report(payload)
        payload["markdown_report"] = str(md_path)

    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="M02_Analyzer Post-Close Outlook Evaluator & Self-Improver")
    parser.add_argument("--no-markdown", action="store_true")
    args = parser.parse_args()

    res = evaluate_and_improve(save_markdown=not args.no_markdown)
    print(json.dumps({
        "target_date": res.get("target_date"),
        "summary": res.get("summary"),
        "self_improvement_applied": res.get("self_improvement_applied"),
        "adjustments": res.get("adjustments", []),
        "markdown_report": res.get("markdown_report"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
