"""Daily stock discovery runner for M02_Analyzer.

Integrates all M02_Analyzer methods:
- SM05_Macro_Analysis: Macro regime (growth, inflation, yield curve, FX)
- SM01_Geographic: Country political stability & geopolitical/diplomatic context
- SM02_Quantitative_Analysis: Global 7-market screening, valuation & trend scores
- SM04_Leading_Alternative_Analysis: Consensus revision & leading signals
- SM03_Qualitative_Analysis & SM06_Innovation_Causal_Analysis: AI qualitative
  overrides via `M02_Analyzer/reports/ai_qualitative_overrides.json`

Applies dynamic context-aware weights (market regime x geopolitics x sector)
and selects top 3 picks each for Long / Medium / Short horizons (9 total),
persisting JSON + Markdown reports for M03_Strategy and M04_PaperTrading.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

M02_ROOT = Path(__file__).resolve().parent
M01_ROOT = M02_ROOT.parent / "M01_Scraper"
REPORTS_DIR = M02_ROOT / "reports"
LATEST_DISCOVERY_PATH = REPORTS_DIR / "daily_discovery.json"
AI_PACKET_PATH = REPORTS_DIR / "discovery_ai_review_packet.json"
AI_OVERRIDES_PATH = REPORTS_DIR / "ai_qualitative_overrides.json"

DEFAULT_MARKETS: tuple[str, ...] = (
    "korea",
    "america",
    "japan",
    "hongkong",
    "china",
    "uk",
    "germany",
)

MARKET_TO_ISO: dict[str, str] = {
    "korea": "KR",
    "america": "US",
    "japan": "JP",
    "hongkong": "CN",
    "china": "CN",
    "uk": "GB",
    "germany": "DE",
}

TECH_INNOVATION_SECTORS = (
    "technology", "electronic", "semiconductor", "health", "biotech",
    "pharma", "industrial", "aerospace", "defense", "communications",
)

for p in (M02_ROOT, M01_ROOT):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _load_macro_context() -> dict[str, Any]:
    """Fetch SM05 macro regime context with safe fallback if offline."""
    try:
        from SM05_Macro_Analysis.sm05_macro import analyze_macro_regime

        res = analyze_macro_regime(fx_days=90)
        mr = res.get("macro_regime", {})
        growth = mr.get("growth_trend", "UP")
        infl = mr.get("inflation_trend", "DOWN")
        real_rate = _safe_float(mr.get("real_rate_pct"), 1.2)
        yc_bps = _safe_float(mr.get("yield_curve_10y_2y_bps"), 20.0)

        if growth == "DOWN" and (yc_bps < 0 or real_rate > 1.8):
            regime_label = "SLOWDOWN_DEFENSIVE"
        elif infl == "UP" and real_rate > 1.5:
            regime_label = "INFLATION_TIGHTENING"
        elif growth == "UP" and infl == "DOWN":
            regime_label = "EXPANSION_RISK_ON"
        else:
            regime_label = "BALANCED_TRANSITION"

        return {
            "regime_label": regime_label,
            "macro_regime": mr,
            "fx_tactical": res.get("fx_tactical", {}),
            "source": "SM05_Macro_Analysis",
        }
    except Exception as exc:
        return {
            "regime_label": "BALANCED_TRANSITION",
            "macro_regime": {"growth_trend": "UP", "inflation_trend": "DOWN", "real_rate_pct": 1.2, "yield_curve_10y_2y_bps": 20.0},
            "fx_tactical": {},
            "source": f"SM05_FALLBACK ({exc})",
        }


def _load_geopolitical_context(markets: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    """Compute per-market geopolitical & diplomatic stability scores via SM01_Geographic."""
    from SM01_Geographic.sm01_geo import GeoStore

    store = GeoStore()
    ctx: dict[str, dict[str, Any]] = {}
    for mkt in markets:
        iso = MARKET_TO_ISO.get(mkt, "US")
        country = store.get_country(iso) or {}
        pol_score = _safe_float(country.get("politics", {}).get("political_stability_score"), 75.0)
        relations = country.get("geopolitics", {}).get("relations", [])
        tension_count = sum(
            1 for r in relations
            if any(k in str(r.get("type", "")).lower() for k in ("rival", "tension", "conflict", "sanction", "경쟁", "갈등"))
        )
        ally_count = max(0, len(relations) - tension_count)
        geo_risk_penalty = min(18.0, tension_count * 4.5)
        geo_score = max(35.0, min(95.0, pol_score - geo_risk_penalty + min(6.0, ally_count * 1.5)))
        if mkt == "hongkong":
            geo_score = max(35.0, geo_score - 5.0)

        # Multiplier for final ranking (0.90 .. 1.06)
        geo_multiplier = round(0.90 + (geo_score / 100.0) * 0.16, 4)
        ctx[mkt] = {
            "iso": iso,
            "country_name": country.get("name_ko", mkt),
            "political_stability_score": pol_score,
            "tension_relations": tension_count,
            "geopolitical_score": round(geo_score, 1),
            "geo_multiplier": geo_multiplier,
            "policy_summary": country.get("politics", {}).get("policy_summary", ""),
        }
    return ctx


def _load_ai_overrides(overrides_path: Path | None = None) -> dict[str, Any]:
    """Load AI qualitative assessment & dynamic weight overrides if present."""
    target = overrides_path or AI_OVERRIDES_PATH
    if not target.exists():
        return {}
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _load_lessons_weight_feedback() -> dict[str, Any]:
    """Self-learning feedback from M05 executor_lessons.json and M06 lessons_learned.json."""
    root = M02_ROOT.parent
    m05_path = root / "M05_InvestmentExecutor" / "state" / "executor_lessons.json"
    m06_path = root / "M06_Monitor" / "memory" / "lessons_learned.json"

    deltas = {"static_val": 0.0, "stat_trend": 0.0, "price_trend": 0.0, "sm03_qual": 0.0, "sm06_causal": 0.0}
    notes: list[str] = []

    # 1. M05 live monthly cost/tax drag & win/loss feedback
    if m05_path.exists():
        try:
            m05_lessons = json.loads(m05_path.read_text(encoding="utf-8"))
            if isinstance(m05_lessons, list) and m05_lessons:
                latest = m05_lessons[-1]
                verdict = str(latest.get("portfolio_verdict", "")).upper()
                cost_drag = _safe_float(latest.get("cost_and_tax_drag_pct"), 0.0)
                if verdict == "LOSS" or cost_drag >= 0.05:
                    deltas["price_trend"] -= 0.04
                    deltas["static_val"] += 0.04
                    notes.append(f"M05 실투자 학습({verdict}, 비용드래그 {cost_drag:.3f}%: 회전율 축소·밸류 상향)")
        except (OSError, json.JSONDecodeError):
            pass

    # 2. M06 gain/loss factor memory feedback
    keyword_map = {
        "static_val": ("value", "per", "pbr", "roe", "roic", "저평가", "밸류", "안전마진"),
        "stat_trend": ("earnings", "eps", "rev", "실적", "가속", "서프라이즈"),
        "price_trend": ("momentum", "trend", "breakout", "추세", "모멘텀", "급등"),
        "sm03_qual": ("moat", "sm03", "해자", "거버넌스", "병목"),
        "sm06_causal": ("sm06", "rnd", "paper", "news", "논문", "국책", "인과"),
    }
    if m06_path.exists():
        try:
            m06_mem = json.loads(m06_path.read_text(encoding="utf-8"))
            gains = " ".join(json.dumps(x, ensure_ascii=False).lower() for x in m06_mem.get("gain_factors", []))
            losses = " ".join(json.dumps(x, ensure_ascii=False).lower() for x in m06_mem.get("loss_factors", []))
            hit_count = 0
            for factor_key, kws in keyword_map.items():
                g_hits = sum(gains.count(k) for k in kws)
                l_hits = sum(losses.count(k) for k in kws)
                net = g_hits - l_hits
                if net != 0:
                    adj = max(-0.06, min(0.06, net * 0.015))
                    deltas[factor_key] += adj
                    hit_count += 1
            if hit_count > 0:
                notes.append(f"M06 득/실 메모리 학습({hit_count}개 팩터 보정)")
        except (OSError, json.JSONDecodeError):
            pass

    # Clamp total self-learning delta per factor
    deltas = {k: round(max(-0.06, min(0.06, v)), 4) for k, v in deltas.items()}
    return {"deltas": deltas, "notes": notes}


def compute_dynamic_weights(
    market: str,
    sector: str,
    macro_ctx: dict[str, Any],
    geo_ctx: dict[str, Any],
    sector_stats: dict[str, float],
    candidate_metrics: dict[str, float] | None = None,
    lessons_feedback: dict[str, Any] | None = None,
    ai_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute dynamic factor weights based on market regime, geopolitics/diplomacy,
    industry status, FX/currency, volatility, leverage, overextension, and self-learning lessons.
    """
    # Baseline weights
    w = {
        "static_val": 0.22,
        "stat_trend": 0.24,
        "price_trend": 0.20,
        "sm03_qual": 0.17,
        "sm06_causal": 0.17,
    }
    drivers: list[str] = []

    # 1. Market situation (SM05 Macro Regime)
    regime = macro_ctx.get("regime_label", "BALANCED_TRANSITION")
    if regime == "EXPANSION_RISK_ON":
        w["price_trend"] += 0.06
        w["sm06_causal"] += 0.04
        w["static_val"] -= 0.06
        w["sm03_qual"] -= 0.04
        drivers.append("거시 확장국면(추세·혁신 비중 확대)")
    elif regime == "INFLATION_TIGHTENING":
        w["static_val"] += 0.07
        w["stat_trend"] += 0.04
        w["price_trend"] -= 0.06
        w["sm06_causal"] -= 0.05
        drivers.append("인플레/긴축국면(밸류·실적 비중 확대)")
    elif regime == "SLOWDOWN_DEFENSIVE":
        w["static_val"] += 0.06
        w["sm03_qual"] += 0.06
        w["price_trend"] -= 0.08
        w["stat_trend"] -= 0.04
        drivers.append("경기둔화/방어국면(안전마진·해자 비중 확대)")
    else:
        drivers.append("거시 균형국면(표준 배분)")

    # 2. Country Geopolitical / Diplomatic Relations (SM01_Geographic)
    mkt_geo = geo_ctx.get(market, {})
    geo_score = _safe_float(mkt_geo.get("geopolitical_score"), 72.0)
    if geo_score < 68.0:
        w["sm03_qual"] += 0.05
        w["sm06_causal"] += 0.05
        w["price_trend"] -= 0.05
        w["stat_trend"] -= 0.05
        drivers.append(f"{market} 지정학·외교 경계({geo_score:.0f}점: 해자·인과 비중 상향)")

    # 3. Industry / Sector Status (Sector Cycle + SM04/Trend)
    sec_lower = (sector or "").lower()
    is_innovation_sector = any(k in sec_lower for k in TECH_INNOVATION_SECTORS)
    if is_innovation_sector:
        w["sm06_causal"] += 0.06
        w["stat_trend"] += 0.03
        w["static_val"] -= 0.09
        drivers.append(f"혁신/기술 섹터({sector or 'Tech'}: R&D·성장 비중 상향)")
    elif sector:
        w["static_val"] += 0.04
        w["sm03_qual"] += 0.02
        w["sm06_causal"] -= 0.06
        drivers.append(f"전통/경기 섹터({sector}: 밸류·해자 비중 상향)")

    sec_mom = _safe_float(sector_stats.get("avg_price_trend"), 50.0)
    if sec_mom >= 65.0:
        w["price_trend"] += 0.04
        w["static_val"] -= 0.04
        drivers.append(f"업황 호조(섹터 평균 추세 {sec_mom:.0f}점)")

    # 4. FX / Currency Risk (for overseas markets when KRW is historically weak)
    fx_pct = _safe_float(macro_ctx.get("fx_tactical", {}).get("usd_krw_percentile"), 50.0)
    if market != "korea" and fx_pct >= 80.0:
        w["static_val"] += 0.05
        w["price_trend"] -= 0.05
        drivers.append(f"환율 고점 경계(USD/KRW 백분위 {fx_pct:.0f}%: 해외 안전마진 상향)")

    # 5. Stock-level Risk Factors: Volatility, Leverage (Debt), Overextension
    cm = candidate_metrics or {}
    vol_20d = _safe_float(cm.get("vol_20d_pct"), 0.0)
    if vol_20d >= 6.0:
        w["static_val"] += 0.05
        w["sm03_qual"] += 0.03
        w["price_trend"] -= 0.08
        drivers.append(f"고변동성 경계(월간 변동성 {vol_20d:.1f}%)")

    debt_ratio = _safe_float(cm.get("debt_ratio_pct"), 0.0)
    if debt_ratio >= 150.0:
        w["static_val"] += 0.06
        w["sm06_causal"] -= 0.03
        w["price_trend"] -= 0.03
        drivers.append(f"고부채 경계(부채비율 {debt_ratio:.0f}%)")

    ret_6m = _safe_float(cm.get("ret_6m_pct"), 0.0)
    if ret_6m >= 60.0:
        w["price_trend"] -= 0.07
        w["static_val"] += 0.04
        w["stat_trend"] += 0.03
        drivers.append(f"단기과열 경계(6개월 +{ret_6m:.0f}%)")

    # 6. Self-learning Feedback from M05/M06 Lessons Learned
    lf = lessons_feedback or {}
    for k, delta in lf.get("deltas", {}).items():
        if k in w:
            w[k] += _safe_float(delta)
    drivers.extend(lf.get("notes", []))

    # 7. AI Qualitative Weight Overrides (if provided by discovery-analyst agent)
    ai_w = (ai_overrides or {}).get("weight_overrides", {}).get(market) or (ai_overrides or {}).get("global_weight_overrides", {})
    for k, delta in (ai_w or {}).items():
        if k in w:
            w[k] += _safe_float(delta)
    if ai_w:
        drivers.append("AI 정성 가중치 오버라이드 반영")

    # Clamp & Normalize to 1.0
    clamped = {k: max(0.05, v) for k, v in w.items()}
    total = sum(clamped.values())
    normalized = {k: round(v / total, 4) for k, v in clamped.items()}
    return {"weights": normalized, "drivers": drivers, "geo_multiplier": mkt_geo.get("geo_multiplier", 1.0)}


def _enrich_sm04_for_top_candidates(
    market_results: dict[str, list[dict[str, Any]]],
    per_market_check: int = 2,
) -> dict[str, dict[str, Any]]:
    """Run SM04 consensus/leading check on top candidates per market (non-blocking)."""
    try:
        from SM04_Leading_Alternative_Analysis.sm04_leading import analyze_consensus_revision
    except Exception:
        return {}

    sm04_map: dict[str, dict[str, Any]] = {}
    for mkt, cands in market_results.items():
        for c in cands[:per_market_check]:
            sym = str(c.get("ticker", "")).strip()
            if not sym:
                continue
            try:
                res = analyze_consensus_revision(sym)
                sm04_map[sym] = res
            except Exception:
                continue
    return sm04_map


SUPPLY_CHAIN_SECTORS = (
    "producer manufacturing", "electronic", "semiconductor", "technology",
    "industrial", "aerospace", "defense", "energy", "utilities",
    "health", "pharma", "biotech", "communications", "transportation",
)


def _compute_supply_chain_score(
    cand: dict[str, Any],
    market: str,
    geo_ctx: dict[str, dict[str, Any]],
    t_ov: dict[str, Any] | None = None,
) -> float:
    """Score beneficiary potential from global supply-chain realignment (friendshoring/reshoring/bottlenecks)."""
    if t_ov and "supply_chain_score" in t_ov:
        return round(max(0.0, min(100.0, _safe_float(t_ov["supply_chain_score"], 50.0))), 2)

    score = 45.0
    sec_lower = str(cand.get("sector") or "").lower()
    if any(k in sec_lower for k in SUPPLY_CHAIN_SECTORS):
        score += 18.0
    if any(k in sec_lower for k in ("finance", "real estate", "commercial services")):
        score -= 10.0

    # Geopolitical alignment bonus (friendshoring hubs: JP/US/KR/DE/GB vs sanctioned exposure)
    geo_score = _safe_float(geo_ctx.get(market, {}).get("geopolitical_score"), 70.0)
    if geo_score >= 76.0:
        score += 10.0
    elif geo_score < 68.0:
        score -= 10.0

    # Growth & R&D proxy (companies winning real capex reallocation show revenue growth + SM06 signal)
    rev_g = _safe_float(cand.get("rev_growth_yoy_pct"))
    if rev_g >= 20.0:
        score += 10.0
    elif rev_g >= 10.0:
        score += 5.0

    sm06 = _safe_float(cand.get("sm06_score"), 50.0)
    score += (sm06 - 50.0) * 0.4
    return round(max(0.0, min(100.0, score)), 2)


def _estimate_independent_forecast(
    cand: dict[str, Any],
    ref_date: date,
) -> dict[str, Any]:
    """Independently estimate each stock's expected return (%) and timeframe (days),
    then classify into Short (<90d), Medium (90-364d), or Long (>=365d).
    """
    price = max(0.01, _safe_float(cand.get("price"), 1.0))
    intrinsic = _safe_float(cand.get("intrinsic_value"), price)
    raw_upside_pct = ((intrinsic - price) / price) * 100.0 if price > 0 else 0.0
    roic = _safe_float(cand.get("roic_pct"))
    roe = _safe_float(cand.get("roe_pct"))
    per = _safe_float(cand.get("per"))
    eps_g = _safe_float(cand.get("eps_growth_pct"))
    rev_g = _safe_float(cand.get("rev_growth_yoy_pct"))
    stat_s = _safe_float(cand.get("stat_trend_score"), 50.0)
    price_s = _safe_float(cand.get("price_trend_score"), 50.0)
    sm03_s = _safe_float(cand.get("sm03_score"), 50.0)
    sm06_s = _safe_float(cand.get("sm06_score"), 50.0)
    sc_s = _safe_float(cand.get("supply_chain_score"), 50.0)
    vol_20d = _safe_float(cand.get("vol_20d_pct"), 4.0)

    # 1. Independent Expected Return (%) driven by growth momentum, intrinsic gap, SM06 & supply-chain tailwinds
    growth_component = max(0.0, min(35.0, eps_g * 0.12 + rev_g * 0.25))
    val_component = max(0.0, min(25.0, raw_upside_pct * 0.25))
    alpha_component = max(0.0, (sm06_s - 50.0) * 0.45 + (sc_s - 50.0) * 0.35 + (sm03_s - 50.0) * 0.20)
    trend_component = max(0.0, (price_s - 50.0) * 0.25)

    exp_ret = round(max(8.0, min(85.0, 8.0 + growth_component + val_component * 0.6 + alpha_component + trend_component * 0.5)), 1)

    # 2. Independent Expected Timeframe (days) based on catalyst speed vs structural realization
    # Fast technical breakout + high vol -> shorter horizon (<90d)
    # Earnings inflection (Stat Trend) -> medium horizon (90~364d)
    # Supply-chain realignment / R&D / deep valuation gap -> longer horizon (>=365d)
    structural_days = 150.0
    structural_days += max(-60.0, (sc_s - 50.0) * 5.0)       # supply-chain realignment takes quarters/years
    structural_days += max(-40.0, (sm06_s - 50.0) * 4.5)     # R&D / roadmap realization takes longer
    structural_days += max(0.0, min(180.0, raw_upside_pct * 0.8))  # large re-rating takes time
    structural_days -= max(0.0, (price_s - 65.0) * 4.2)      # strong immediate trend shortens time-to-target
    structural_days -= max(0.0, (vol_20d - 4.0) * 10.0)      # higher volatility reaches move faster

    est_days = int(max(21, min(730, round(structural_days))))

    # 3. Classify horizon strictly from estimated_days (no forced coupling)
    if est_days < 90:
        horizon = "short"
        horizon_label = f"단기 ({est_days}일 / ~{max(1, round(est_days / 7))}주)"
    elif est_days < 365:
        horizon = "medium"
        horizon_label = f"중기 ({est_days}일 / ~{max(3, round(est_days / 30))}개월)"
    else:
        horizon = "long"
        years = est_days / 365.0
        horizon_label = f"장기 ({est_days}일 / ~{years:.1f}년)"

    target_date = (ref_date + timedelta(days=est_days)).isoformat()
    target_price = round(price * (1.0 + exp_ret / 100.0), 2)

    ai_note = str(cand.get("ai_qualitative_note", "")).strip()
    if horizon == "long":
        reason = (
            f"성장 모멘텀(매출 +{rev_g:.1f}%·EPS +{eps_g:.1f}%)과 공급망 재편 수혜({sc_s:.1f}점)·"
            f"SM06 병목 인과({sm06_s:.1f}점)가 결합된 구조적 장기 성장 후보 (ROIC {roic:.1f}%, PER {per:.1f}배)"
        )
        basis = (
            f"매출·EPS 성장 모멘텀과 공급망 재편/R&D 반영 시 약 {est_days}일 내 +{exp_ret:.1f}% 목표가 도달 추정"
        )
    elif horizon == "medium":
        reason = (
            f"실적 가속(Stat Trend {stat_s:.1f}점)·매출 성장 +{rev_g:.1f}% 및 공급망/해자 요인({sc_s:.1f}/{sm03_s:.1f}점)이 "
            f"분기 실적에 반영되는 중기 리레이팅 후보"
        )
        basis = (
            f"실적 가속도({stat_s:.1f}점) 및 멀티플 정상화 속도 감안 시 약 {est_days}일 내 +{exp_ret:.1f}% 목표가 도달 추정"
        )
    else:
        reason = (
            f"단기 가격 추세 정합성(Price Trend {price_s:.1f}점)과 변동성({vol_20d:.1f}%)·유동성을 바탕으로 "
            f"3개월 내 빠른 목표가 도달이 기대되는 단기 모멘텀 후보"
        )
        basis = (
            f"단기 추세 속도({price_s:.1f}점) 및 변동성({vol_20d:.1f}%) 기반 약 {est_days}일 내 +{exp_ret:.1f}% 도달 추정"
        )

    if ai_note:
        reason = f"{reason} | [AI 정성평가] {ai_note}"

    return {
        **cand,
        "horizon": horizon,
        "estimated_days": est_days,
        "expected_horizon_label": horizon_label,
        "target_date": target_date,
        "target_price": target_price,
        "expected_return_pct": exp_ret,
        "selection_reason": reason,
        "forecast_basis": basis,
    }


def compute_dynamic_long_weights(
    market: str,
    sector: str,
    macro_ctx: dict[str, Any],
    geo_ctx: dict[str, Any],
    candidate_metrics: dict[str, float] | None = None,
    lessons_feedback: dict[str, Any] | None = None,
    ai_overrides: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Compute dynamic weights specifically for Long-term (>= 1yr) selection."""
    lw = {
        "growth_momentum": 0.35,
        "supply_chain": 0.25,
        "sm06_causal": 0.15,
        "sm03_qual": 0.10,
        "static_val": 0.15,
    }

    # 1. Market regime (SM05)
    regime = macro_ctx.get("regime_label", "BALANCED_TRANSITION")
    if regime == "EXPANSION_RISK_ON":
        lw["growth_momentum"] += 0.08
        lw["sm06_causal"] += 0.04
        lw["static_val"] -= 0.06
        lw["sm03_qual"] -= 0.06
    elif regime == "INFLATION_TIGHTENING":
        lw["static_val"] += 0.08
        lw["supply_chain"] += 0.04
        lw["growth_momentum"] -= 0.07
        lw["sm06_causal"] -= 0.05
    elif regime == "SLOWDOWN_DEFENSIVE":
        lw["sm03_qual"] += 0.08
        lw["static_val"] += 0.07
        lw["growth_momentum"] -= 0.10
        lw["sm06_causal"] -= 0.05

    # 2. Country geopolitics & diplomacy (SM01)
    geo_score = _safe_float(geo_ctx.get(market, {}).get("geopolitical_score"), 72.0)
    if geo_score < 68.0:
        lw["supply_chain"] += 0.08
        lw["sm06_causal"] += 0.05
        lw["growth_momentum"] -= 0.08
        lw["static_val"] -= 0.05
    elif geo_score >= 78.0:
        lw["supply_chain"] += 0.04
        lw["growth_momentum"] += 0.03
        lw["static_val"] -= 0.07

    # 3. Industry / supply-chain sector status
    sec_lower = (sector or "").lower()
    if any(k in sec_lower for k in SUPPLY_CHAIN_SECTORS):
        lw["supply_chain"] += 0.07
        lw["sm06_causal"] += 0.04
        lw["static_val"] -= 0.06
        lw["sm03_qual"] -= 0.05
    else:
        lw["sm03_qual"] += 0.05
        lw["static_val"] += 0.05
        lw["supply_chain"] -= 0.06
        lw["sm06_causal"] -= 0.04

    # 4. Leverage risk
    cm = candidate_metrics or {}
    if _safe_float(cm.get("debt_ratio_pct"), 0.0) >= 150.0:
        lw["static_val"] += 0.08
        lw["growth_momentum"] -= 0.04
        lw["sm06_causal"] -= 0.04

    # 5. Self-learning feedback (M05/M06 lessons)
    lf_deltas = (lessons_feedback or {}).get("deltas", {})
    lw["static_val"] += _safe_float(lf_deltas.get("static_val"))
    lw["growth_momentum"] += _safe_float(lf_deltas.get("stat_trend"))
    lw["sm03_qual"] += _safe_float(lf_deltas.get("sm03_qual"))
    lw["sm06_causal"] += _safe_float(lf_deltas.get("sm06_causal"))

    # 6. AI qualitative long weight overrides
    ai_lw = (ai_overrides or {}).get("long_weight_overrides", {})
    for k, delta in (ai_lw or {}).items():
        if k in lw:
            lw[k] += _safe_float(delta)

    clamped = {k: max(0.05, v) for k, v in lw.items()}
    total = sum(clamped.values())
    return {k: round(v / total, 4) for k, v in clamped.items()}


def _horizon_scores(
    c: dict[str, Any],
    dyn_w: dict[str, float],
    long_w: dict[str, float],
    geo_multiplier: float,
) -> tuple[float, float, float]:
    """Compute (long_score, medium_score, short_score) using dynamic weights for every horizon."""
    price = max(0.0001, _safe_float(c.get("price"), 1.0))
    intrinsic = _safe_float(c.get("intrinsic_value"), price)
    mos_pct = max(-30.0, min(80.0, ((intrinsic - price) / price) * 100.0))
    roic = max(0.0, min(50.0, _safe_float(c.get("roic_pct"))))
    roe = max(0.0, min(50.0, _safe_float(c.get("roe_pct"))))
    static_val = min(100.0, max(0.0, 0.5 * (40.0 + mos_pct) + 0.5 * (roic * 1.6 + roe * 0.8)))

    stat_trend = _safe_float(c.get("stat_trend_score"), 50.0)
    price_trend = _safe_float(c.get("price_trend_score"), 50.0)
    sm03 = _safe_float(c.get("sm03_score"), 50.0)
    sm06 = _safe_float(c.get("sm06_score"), 50.0)
    sc_score = _safe_float(c.get("supply_chain_score"), 50.0)
    sm04_bonus = _safe_float(c.get("sm04_bonus"), 0.0)
    eps_g = max(-20.0, min(100.0, _safe_float(c.get("eps_growth_pct"))))
    rev_g = max(-20.0, min(100.0, _safe_float(c.get("rev_growth_yoy_pct"))))
    growth_momentum = min(100.0, max(0.0, 0.45 * stat_trend + 0.30 * (30.0 + rev_g * 0.8) + 0.25 * (30.0 + eps_g * 0.5)))

    base_comp = (
        dyn_w["static_val"] * static_val
        + dyn_w["stat_trend"] * min(100.0, stat_trend + sm04_bonus)
        + dyn_w["price_trend"] * price_trend
        + dyn_w["sm03_qual"] * sm03
        + dyn_w["sm06_causal"] * sm06
    )

    # Long: fully dynamic weights across growth momentum, supply-chain realignment, SM06, SM03, and value
    long_score = (
        long_w["growth_momentum"] * growth_momentum
        + long_w["supply_chain"] * sc_score
        + long_w["sm06_causal"] * sm06
        + long_w["sm03_qual"] * sm03
        + long_w["static_val"] * static_val
    ) * geo_multiplier
    medium_score = (0.45 * base_comp + 0.35 * min(100.0, stat_trend + sm04_bonus) + 0.20 * sm03) * geo_multiplier
    short_score = (0.40 * base_comp + 0.60 * price_trend) * geo_multiplier
    return round(long_score, 2), round(medium_score, 2), round(short_score, 2)


def select_horizon_top_picks(
    market_results: dict[str, list[dict[str, Any]]],
    macro_ctx: dict[str, Any],
    geo_ctx: dict[str, dict[str, Any]],
    sm04_map: dict[str, dict[str, Any]],
    ai_overrides: dict[str, Any],
    lessons_feedback: dict[str, Any] | None = None,
    per_horizon: int = 3,
    ref_date: date | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Independently forecast each stock's upside & days, then select top 3 each for Short/Medium/Long."""
    today_date = ref_date or datetime.now().date()

    sector_buckets: dict[str, list[float]] = {}
    for cands in market_results.values():
        for c in cands:
            sec = str(c.get("sector") or "Unknown")
            sector_buckets.setdefault(sec, []).append(_safe_float(c.get("price_trend_score"), 50.0))
    sector_avgs = {sec: sum(vals) / len(vals) for sec, vals in sector_buckets.items() if vals}

    ticker_overrides = ai_overrides.get("tickers", {})
    pool: list[dict[str, Any]] = []
    for mkt, cands in market_results.items():
        for c in cands:
            sym = str(c.get("ticker", "")).strip()
            enriched = {**c, "market": mkt}

            sm04_info = sm04_map.get(sym, {})
            if sm04_info:
                rev_signal = str(sm04_info.get("revision_signal", "")).upper()
                enriched["sm04_bonus"] = 8.0 if "POSITIVE" in rev_signal or "UP" in rev_signal else 0.0

            t_ov = ticker_overrides.get(sym, {})
            if t_ov:
                if "sm03_score" in t_ov:
                    enriched["sm03_score"] = _safe_float(t_ov["sm03_score"], enriched.get("sm03_score", 50.0))
                if "sm06_score" in t_ov:
                    enriched["sm06_score"] = _safe_float(t_ov["sm06_score"], enriched.get("sm06_score", 50.0))
                if t_ov.get("note"):
                    enriched["ai_qualitative_note"] = str(t_ov["note"])
                if t_ov.get("intro"):
                    enriched["company_intro"] = str(t_ov["intro"])

            if not enriched.get("company_intro"):
                sec_disp = str(c.get("sector") or "기타 산업")
                enriched["company_intro"] = f"{mkt} 시장 {sec_disp} 업계 소속 기업 ({c.get('name') or sym})"

            enriched["supply_chain_score"] = _compute_supply_chain_score(enriched, mkt, geo_ctx, t_ov)

            sec = str(c.get("sector") or "Unknown")
            dyn = compute_dynamic_weights(
                market=mkt,
                sector=sec,
                macro_ctx=macro_ctx,
                geo_ctx=geo_ctx,
                sector_stats={"avg_price_trend": sector_avgs.get(sec, 50.0)},
                candidate_metrics={
                    "vol_20d_pct": _safe_float(c.get("vol_20d_pct")),
                    "debt_ratio_pct": _safe_float(c.get("debt_ratio_pct")),
                    "ret_6m_pct": _safe_float(c.get("ret_6m_pct")),
                },
                lessons_feedback=lessons_feedback,
                ai_overrides=ai_overrides,
            )
            long_w = compute_dynamic_long_weights(
                market=mkt,
                sector=sec,
                macro_ctx=macro_ctx,
                geo_ctx=geo_ctx,
                candidate_metrics={
                    "vol_20d_pct": _safe_float(c.get("vol_20d_pct")),
                    "debt_ratio_pct": _safe_float(c.get("debt_ratio_pct")),
                    "ret_6m_pct": _safe_float(c.get("ret_6m_pct")),
                },
                lessons_feedback=lessons_feedback,
                ai_overrides=ai_overrides,
            )
            enriched["dynamic_weights"] = dyn["weights"]
            enriched["long_dynamic_weights"] = long_w
            enriched["weight_drivers"] = dyn["drivers"]
            enriched["geo_score"] = geo_ctx.get(mkt, {}).get("geopolitical_score", 72.0)

            l_s, m_s, s_s = _horizon_scores(enriched, dyn["weights"], long_w, dyn["geo_multiplier"])
            enriched["_scores"] = {"long": l_s, "medium": m_s, "short": s_s}
            forecasted = _estimate_independent_forecast(enriched, today_date)
            pool.append(forecasted)

    # First pick naturally bucketed stocks by their own independent timeframe score
    selected: dict[str, list[dict[str, Any]]] = {"long": [], "medium": [], "short": []}
    used_tickers: set[str] = set()

    for h_key in ("long", "medium", "short"):
        natural = [x for x in pool if x["horizon"] == h_key and x.get("ticker") not in used_tickers]
        natural.sort(key=lambda x: x["_scores"][h_key], reverse=True)
        for item in natural[:per_horizon]:
            clean_item = {k: v for k, v in item.items() if k != "_scores"}
            clean_item["horizon_score"] = item["_scores"][h_key]
            selected[h_key].append(clean_item)
            used_tickers.add(str(item["ticker"]))

    # Backfill if any bucket had fewer than per_horizon candidates
    for h_key in ("long", "medium", "short"):
        if len(selected[h_key]) >= per_horizon:
            continue
        fallback_ranked = sorted(
            [x for x in pool if x.get("ticker") not in used_tickers],
            key=lambda x: x["_scores"][h_key],
            reverse=True,
        )
        for item in fallback_ranked:
            clean_item = {k: v for k, v in item.items() if k != "_scores"}
            clean_item["horizon_score"] = item["_scores"][h_key]
            selected[h_key].append(clean_item)
            used_tickers.add(str(item["ticker"]))
            if len(selected[h_key]) >= per_horizon:
                break

    ordered_tickers: list[str] = []
    for h_key in ("long", "medium", "short"):
        for item in selected[h_key]:
            ordered_tickers.append(str(item["ticker"]))

    return selected, ordered_tickers


def _build_ai_review_packet(
    horizons: dict[str, list[dict[str, Any]]],
    macro_ctx: dict[str, Any],
    geo_ctx: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build a compact context packet for the discovery-analyst AI agent to perform qualitative review."""
    review_items = []
    for h_key in ("long", "medium", "short"):
        for c in horizons.get(h_key, []):
            review_items.append({
                "horizon": h_key,
                "ticker": c.get("ticker"),
                "name": c.get("name"),
                "market": c.get("market"),
                "sector": c.get("sector"),
                "dynamic_weights": c.get("dynamic_weights"),
                "weight_drivers": c.get("weight_drivers"),
                "geo_score": c.get("geo_score"),
                "sm03_score": c.get("sm03_score"),
                "sm06_score": c.get("sm06_score"),
            })
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "macro_context": macro_ctx,
        "geopolitical_context": geo_ctx,
        "candidates_for_ai_review": review_items,
        "override_instructions": (
            "Write qualitative adjustments to M02_Analyzer/reports/ai_qualitative_overrides.json "
            "with keys: 'tickers' ({ticker: {sm03_score, sm06_score, note}}) and optional "
            "'global_weight_overrides' / 'weight_overrides', then re-run daily_discovery.py --force."
        ),
    }


def load_latest_discovery(
    discovery_path: Path | None = None,
    max_age_days: int = 1,
    today: date | None = None,
) -> dict[str, Any] | None:
    """Load the latest M02 daily discovery JSON if present and within max_age_days."""
    target = discovery_path or LATEST_DISCOVERY_PATH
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

    ref_today = today or datetime.now().date()
    if (ref_today - gen_date).days > max_age_days:
        return None
    return data


def get_discovery_tickers(
    market: str | None = None,
    top_n_per_market: int = 3,
    discovery_path: Path | None = None,
    max_age_days: int = 1,
) -> list[str]:
    """Return curated top discovered ticker symbols (Long/Medium/Short) from latest snapshot."""
    data = load_latest_discovery(discovery_path=discovery_path, max_age_days=max_age_days)
    if not data:
        return []

    if market is None and data.get("top_tickers"):
        return [str(t) for t in data["top_tickers"]]

    markets_map = data.get("markets", {})
    selected_markets = [market] if market else list(markets_map.keys())
    tickers: list[str] = []
    for mkt in selected_markets:
        for cand in markets_map.get(mkt, [])[:top_n_per_market]:
            sym = str(cand.get("ticker", "")).strip()
            if sym and sym not in tickers:
                tickers.append(sym)
    return tickers


def run_daily_discovery(
    markets: tuple[str, ...] = DEFAULT_MARKETS,
    limit: int = 15,
    per_horizon: int = 3,
    force: bool = False,
    discovery_path: Path | None = None,
    save_markdown: bool = True,
) -> dict[str, Any]:
    """Run daily M02 discovery across global markets using SM01+SM02+SM04+SM05+AI overrides."""
    target_path = discovery_path or LATEST_DISCOVERY_PATH
    today_dt = datetime.now()
    today_str = today_dt.strftime("%Y-%m-%d")

    if not force:
        existing = load_latest_discovery(discovery_path=target_path, max_age_days=0)
        if existing and existing.get("generated_date") == today_str and existing.get("horizons"):
            return {**existing, "cached_today": True}

    from SM02_Quantitative_Analysis.sm02_quant import screen_mid_small_cap_candidates
    from reports.report_manager import save_daily_discovery_report

    macro_ctx = _load_macro_context()
    geo_ctx = _load_geopolitical_context(markets)
    lessons_feedback = _load_lessons_weight_feedback()
    ai_overrides = _load_ai_overrides()

    market_results: dict[str, list[dict[str, Any]]] = {}
    errors: dict[str, str] = {}
    for mkt in markets:
        try:
            res = screen_mid_small_cap_candidates(market=mkt, limit=limit)
            market_results[mkt] = list(res.get("candidates", []))
        except Exception as exc:
            market_results[mkt] = []
            errors[mkt] = str(exc)

    sm04_map = _enrich_sm04_for_top_candidates(market_results, per_market_check=2)

    horizons, top_tickers = select_horizon_top_picks(
        market_results=market_results,
        macro_ctx=macro_ctx,
        geo_ctx=geo_ctx,
        sm04_map=sm04_map,
        ai_overrides=ai_overrides,
        lessons_feedback=lessons_feedback,
        per_horizon=per_horizon,
        ref_date=today_dt.date(),
    )

    payload: dict[str, Any] = {
        "module": "M02_Analyzer",
        "generated_at": today_dt.isoformat(timespec="seconds"),
        "generated_date": today_str,
        "data_origin": "LIVE" if any(market_results.values()) else "FALLBACK",
        "macro_context": macro_ctx,
        "geopolitical_context": geo_ctx,
        "lessons_weight_feedback": lessons_feedback,
        "ai_overrides_applied": bool(ai_overrides),
        "horizons": horizons,
        "top_tickers": top_tickers,
        "markets": market_results,
        "counts": {m: len(v) for m, v in market_results.items()},
        "horizon_counts": {k: len(v) for k, v in horizons.items()},
        "errors": errors,
        "cached_today": False,
    }

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    dated_path = target_path.parent / today_str / "daily_discovery.json"
    dated_path.parent.mkdir(parents=True, exist_ok=True)
    dated_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    ai_packet = _build_ai_review_packet(horizons, macro_ctx, geo_ctx)
    AI_PACKET_PATH.write_text(json.dumps(ai_packet, ensure_ascii=False, indent=2), encoding="utf-8")

    if save_markdown:
        md_path = save_daily_discovery_report(payload)
        payload["markdown_report"] = str(md_path)

    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="M02_Analyzer Daily Stock Discovery Runner")
    parser.add_argument("--markets", nargs="+", default=list(DEFAULT_MARKETS), choices=list(DEFAULT_MARKETS))
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--per-horizon", type=int, default=3, help="Top picks per horizon (long/medium/short)")
    parser.add_argument("--force", action="store_true", help="Re-run even if today's snapshot already exists")
    parser.add_argument("--no-markdown", action="store_true", help="Skip generating Markdown report")
    args = parser.parse_args()

    res = run_daily_discovery(
        markets=tuple(args.markets),
        limit=args.limit,
        per_horizon=args.per_horizon,
        force=args.force,
        save_markdown=not args.no_markdown,
    )
    print(json.dumps({
        "generated_date": res["generated_date"],
        "data_origin": res["data_origin"],
        "macro_regime": res.get("macro_context", {}).get("regime_label"),
        "ai_overrides_applied": res.get("ai_overrides_applied", False),
        "counts": res["counts"],
        "horizon_counts": res.get("horizon_counts", {}),
        "top_tickers": res["top_tickers"],
        "markdown_report": res.get("markdown_report"),
        "cached_today": res.get("cached_today", False),
        "errors": res.get("errors", {}),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
