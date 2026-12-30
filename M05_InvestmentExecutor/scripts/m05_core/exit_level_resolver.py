"""Dynamic Stop-Loss / Take-Profit / Pyramiding resolver using M02, M03, and M04 results."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .config import M02_ROOT, M03_ROOT, M04_ROOT

# M03 strategy-group baseline exit profiles (stop_pct, base_tp_pct, min_rr)
STRATEGY_EXIT_PROFILES: dict[str, dict[str, float]] = {
    "SM01": {"default_stop_pct": 8.0, "default_tp_pct": 15.0, "max_tp_pct": 25.0, "min_rr": 1.5},
    "SM02": {"default_stop_pct": 6.5, "default_tp_pct": 11.0, "max_tp_pct": 16.0, "min_rr": 1.5},
    "SM03": {"default_stop_pct": 7.0, "default_tp_pct": 12.0, "max_tp_pct": 20.0, "min_rr": 1.5},
    "SM04": {"default_stop_pct": 7.0, "default_tp_pct": 12.0, "max_tp_pct": 18.0, "min_rr": 1.5},
    "SM05": {"default_stop_pct": 5.5, "default_tp_pct": 8.5, "max_tp_pct": 10.0, "min_rr": 1.5},  # Covered-call upside cap
}


def round_tick(price: float, market: str) -> float:
    """Round price to exchange tick size (KRX ETF=5 KRW, US=$0.01)."""
    m = market.upper()
    if m.startswith("US"):
        return round(price, 2)
    if "ETF" in m:
        return float(round(price / 5.0) * 5)
    if price >= 50_000:
        return float(round(price / 100.0) * 100)
    if price >= 10_000:
        return float(round(price / 50.0) * 50)
    return float(round(price / 10.0) * 10)


def _load_m04_strategy_stats(strategy_id: str, regime: str) -> dict[str, Any]:
    reports = sorted((M04_ROOT / "reports").glob("strategy_evaluation_*.json"))
    if not reports:
        return {}
    try:
        data = json.loads(reports[-1].read_text(encoding="utf-8"))
        for ev in data.get("evaluations", []):
            if ev.get("strategy_id") == strategy_id:
                regime_mdd = None
                regime_pf = None
                for sr in ev.get("scenario_results", []):
                    if str(sr.get("regime", "")).upper() == regime.upper():
                        regime_mdd = abs(float(sr.get("mdd_pct", 0.0)))
                        regime_pf = float(sr.get("profit_factor", 1.0))
                        break
                return {
                    "verdict": ev.get("verdict", "WATCH"),
                    "rep_avg_sharpe": float(ev.get("rep_avg_sharpe", 0.0)),
                    "exc_worst_mdd_pct": abs(float(ev.get("exc_worst_mdd_pct", 8.0))),
                    "regime_mdd_pct": regime_mdd,
                    "regime_profit_factor": regime_pf,
                }
    except Exception:
        pass
    return {}


def _fetch_m02_signals(symbol: str, market: str, entry_price: float) -> dict[str, Any]:
    """Read M02 quantitative upside & qualitative/leading signals when applicable (stocks)."""
    if "ETF" in market.upper():
        return {"source": "ETF_VOLATILITY_PROFILE", "upside_pct": None, "qual_risk_penalty": 0.0}

    if M02_ROOT.exists() and str(M02_ROOT) not in sys.path:
        sys.path.insert(0, str(M02_ROOT))
    try:
        from SM04_Leading_Alternative_Analysis.sm04_leading import analyze_consensus_revision

        ticker_arg = f"NASDAQ:{symbol}" if market.upper().startswith("US") else f"KRX:{symbol}"
        cons = analyze_consensus_revision(ticker=ticker_arg)
        upside = cons.get("target_upside_pct")
        if upside is not None:
            return {
                "source": "M02_SM04_CONSENSUS",
                "upside_pct": float(upside),
                "qual_risk_penalty": 0.0,
            }
    except Exception:
        pass
    return {"source": "M02_FALLBACK", "upside_pct": None, "qual_risk_penalty": 0.0}


def _compute_m03_atr_stop_pct(
    entry_price: float,
    atr_value: float | None,
    default_stop_pct: float,
) -> tuple[float, str]:
    """Use M03 ATR x 2.0 stop distance when ATR is supplied, bounded to [3%, 12%]."""
    if atr_value and atr_value > 0 and entry_price > 0:
        atr_stop_pct = ((atr_value * 2.0) / entry_price) * 100.0
        bounded = max(3.0, min(12.0, atr_stop_pct))
        return round(bounded, 2), "M03_ATR_2X"
    return default_stop_pct, "M03_STRATEGY_PROFILE"


def resolve_dynamic_exit_levels(
    *,
    symbol: str,
    entry_price: float,
    market: str,
    qty: int = 1,
    strategy_id: str = "SM01_S2M01_Value_Quality_Long",
    regime: str = "SIDEWAYS",
    atr_value: float | None = None,
    m02_upside_override_pct: float | None = None,
    use_live_m02: bool = False,
) -> dict[str, Any]:
    """Compute stop-loss, take-profit, and pyramiding levels from M02 + M03 + M04."""
    group = strategy_id.split("_")[0] if "_" in strategy_id else "SM01"
    profile = STRATEGY_EXIT_PROFILES.get(group, STRATEGY_EXIT_PROFILES["SM01"])

    # 1. M03 Volatility / Strategy-profile stop-loss (%)
    stop_pct, stop_src = _compute_m03_atr_stop_pct(entry_price, atr_value, profile["default_stop_pct"])

    # 2. M04 Paper-trading dry-run adjustment (tighten stop if M04 regime MDD is tighter or verdict is IMPROVE/WATCH)
    m04 = _load_m04_strategy_stats(strategy_id, regime)
    m04_verdict = m04.get("verdict", "WATCH")
    m04_regime_mdd = m04.get("regime_mdd_pct")
    if m04_regime_mdd and m04_regime_mdd > 2.0:
        # Blend M03 stop with M04 observed regime MDD (never wider than profile default)
        stop_pct = round(min(stop_pct, max(3.5, m04_regime_mdd * 1.15)), 2)
    if m04_verdict in ("IMPROVE", "WATCH"):
        stop_pct = round(max(3.5, stop_pct * 0.90), 2)

    # 3. M02 Upside potential (DCF/Consensus) + Qualitative adjustment
    if m02_upside_override_pct is not None:
        m02_info = {"source": "M02_OVERRIDE", "upside_pct": float(m02_upside_override_pct), "qual_risk_penalty": 0.0}
    elif use_live_m02:
        m02_info = _fetch_m02_signals(symbol, market, entry_price)
    else:
        m02_info = {"source": "M03_STRATEGY_PROFILE", "upside_pct": None, "qual_risk_penalty": 0.0}

    tp_pct = profile["default_tp_pct"]
    if m02_info["upside_pct"] is not None and m02_info["upside_pct"] > 0:
        # Capture ~75% of M02 upside potential, capped by strategy max_tp_pct
        tp_pct = min(profile["max_tp_pct"], m02_info["upside_pct"] * 0.75)

    # Enforce M03 Universal Rule: Risk/Reward >= 1.5x
    min_tp_for_rr = round(stop_pct * profile["min_rr"], 2)
    tp_pct = round(max(tp_pct, min_tp_for_rr), 2)

    # Pyramiding trigger: half of stop distance above entry (hypothesis confirmation)
    pyr_pct = round(max(2.5, stop_pct * 0.5), 2)
    stop_price = round_tick(entry_price * (1.0 - stop_pct / 100.0), market)
    tp_price = round_tick(entry_price * (1.0 + tp_pct / 100.0), market)

    # M03 Section 8: Partial scale-out & short-term shock de-risking plan
    m03_scripts = M03_ROOT / "scripts"
    if m03_scripts.exists() and str(m03_scripts) not in sys.path:
        sys.path.insert(0, str(m03_scripts))
    from m03_core.universal_rules import compute_partial_exit_plan

    partial_plan = compute_partial_exit_plan(
        entry_price=entry_price,
        qty=qty,
        stop_loss_price=stop_price,
        take_profit_price=tp_price,
        tick_round_fn=lambda p: round_tick(p, market),
    )

    return {
        "entry_price": round(entry_price, 4),
        "stop_loss_price": stop_price,
        "take_profit_price": tp_price,
        "pyramiding_trigger_price": round_tick(entry_price * (1.0 + pyr_pct / 100.0), market),
        "stop_loss_pct": -stop_pct,
        "take_profit_pct": tp_pct,
        "averaging_down": "FORBIDDEN",
        "stop_loss_rule": "MONITOR_AND_MARKET_SELL_ON_BREACH",
        "partial_exit_plan": partial_plan,
        "reference_sources": {
            "m02_source": m02_info["source"],
            "m02_upside_pct": m02_info["upside_pct"],
            "m03_stop_source": stop_src,
            "m03_strategy_group": group,
            "m04_verdict": m04_verdict,
            "m04_regime_mdd_pct": m04_regime_mdd,
        },
    }
