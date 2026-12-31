"""Capital sizing, deposit request/confirmation, and M04+Regime+M05-priority allocation."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import (
    BASE_STRATEGY_UNITS_KRW,
    DEFAULT_CASH_BUFFER_RATIO,
    DEFAULT_COST_RESERVE_RATIO,
    M04_ROOT,
    MAX_SINGLE_STRATEGY_WEIGHT,
    REPORTS_DIR,
    STATE_DIR,
    ensure_dirs,
    guard_execution_data_origin,
)

VERDICT_MULTIPLIER: dict[str, float] = {
    "ACTIVE": 1.00,
    "WATCH": 0.60,
    "IMPROVE": 0.35,
    "RETIRE": 0.00,
}

REGIME_CASH_FLOOR: dict[str, float] = {
    "BULL": 0.15,
    "SIDEWAYS": 0.20,
    "HIGH_VOL": 0.25,
    "STAGFLATION": 0.30,
    "BEAR": 0.35,
    "CRISIS": 0.45,
}


def _load_latest_m04_evaluation() -> dict[str, Any]:
    reports = sorted((M04_ROOT / "reports").glob("strategy_evaluation_*.json"))
    if not reports:
        return {"evaluations": [], "generated_at": None}
    return json.loads(reports[-1].read_text(encoding="utf-8"))


def _load_live_overrides() -> dict[str, Any]:
    path = STATE_DIR / "live_strategy_overrides.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


_M02_MKT_TO_CANONICAL: dict[str, str] = {
    "korea": "KRX",
    "krx": "KRX",
    "kospi": "KRX",
    "kosdaq": "KRX",
    "kr_etf_equity": "KRX",
    "kr_etf_overseas": "KRX",
    "america": "US",
    "us": "US",
    "us_stock": "US",
    "us_etf": "US",
    "nasd": "US",
    "nasdaq": "US",
    "nyse": "US",
    "amex": "US",
    "japan": "JPX",
    "jpx": "JPX",
    "tse": "JPX",
    "uk": "LSE",
    "lse": "LSE",
    "hongkong": "HKEX",
    "hkex": "HKEX",
    "china": "SSE",
    "sse": "SSE",
    "szse": "SSE",
    "germany": "XETR",
    "xetr": "XETR",
    "fwb": "XETR",
}

_M06_REGIME_MAP: dict[str, str] = {
    "event_surge": "CRISIS",
    "volatility_alert": "HIGH_VOL",
    "normal": "SIDEWAYS",
}


def resolve_adaptive_markets(
    now: datetime | None = None,
) -> dict[str, Any]:
    """Adaptively derive target markets from held positions, allocations, and M02 discovery."""
    markets: set[str] = set()

    # 1. Held positions (exit_orders.json)
    exits_path = STATE_DIR / "exit_orders.json"
    if exits_path.exists():
        try:
            exits = json.loads(exits_path.read_text(encoding="utf-8"))
            for pos in exits.get("positions", {}).values():
                raw_m = str(pos.get("market", "")).lower()
                if raw_m in _M02_MKT_TO_CANONICAL:
                    markets.add(_M02_MKT_TO_CANONICAL[raw_m])
        except (OSError, json.JSONDecodeError):
            pass

    # 2. Recent/active discovery picks (M02 daily_discovery.json)
    m02_root = M04_ROOT.parent / "M02_Analyzer"
    if m02_root.exists() and str(m02_root) not in sys.path:
        sys.path.insert(0, str(m02_root))
    try:
        from daily_discovery import load_latest_discovery  # type: ignore[import-not-found]

        disc = load_latest_discovery(max_age_days=1) or {}
        for h_items in disc.get("horizons", {}).values():
            for cand in h_items:
                raw_m = str(cand.get("market", "")).lower()
                if raw_m in _M02_MKT_TO_CANONICAL:
                    markets.add(_M02_MKT_TO_CANONICAL[raw_m])
    except Exception:
        pass

    # Default baseline only if zero positions and zero discovery exist
    if not markets:
        markets = {"KRX", "US"}

    # Check open status via M01 market_hours where supported
    m01_scrapers = M04_ROOT.parent / "M01_Scraper" / "scrapers"
    if m01_scrapers.exists() and str(m01_scrapers) not in sys.path:
        sys.path.insert(0, str(m01_scrapers))

    open_markets: list[str] = []
    market_status: dict[str, bool] = {}
    try:
        import market_hours  # type: ignore[import-not-found]

        for mkt in sorted(markets):
            if mkt in ("KRX", "US", "JPX", "LSE"):
                st = market_hours.get_market_status(mkt, now=now)
                is_open = bool(st.get("is_regular_open", False))
            else:
                is_open = False
            market_status[mkt] = is_open
            if is_open:
                open_markets.append(mkt)
    except Exception:
        market_status = {m: False for m in sorted(markets)}

    return {
        "active_markets": sorted(markets),
        "open_markets": open_markets,
        "any_market_open": bool(open_markets),
        "market_status": market_status,
    }


def resolve_m02_m06_directive(
    m02_regime: str | None = None,
    m06_regime_raw: str | None = None,
    any_market_open: bool | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Always consult BOTH M02 and M06; on conflict, prefer M02 after-hours and M06 intraday."""
    market_ctx = resolve_adaptive_markets(now=now)
    is_intraday = market_ctx["any_market_open"] if any_market_open is None else bool(any_market_open)

    # Read M02 market-open outlook if not overridden
    m02_val = m02_regime
    if m02_val is None:
        m02_root = M04_ROOT.parent / "M02_Analyzer"
        if m02_root.exists() and str(m02_root) not in sys.path:
            sys.path.insert(0, str(m02_root))
        try:
            from market_open_outlook import load_latest_outlook  # type: ignore[import-not-found]

            outlook = load_latest_outlook(max_age_days=1)
            if outlook and str(outlook.get("data_origin", "")).upper() == "LIVE":
                rec = str(outlook.get("global_recommended_regime", "")).upper()
                if rec in ("BULL", "BEAR", "SIDEWAYS", "HIGH_VOL", "STAGFLATION", "CRISIS"):
                    m02_val = rec
        except Exception:
            pass

    # Read M06 Monitor cycle_state.json if not overridden
    m06_raw = m06_regime_raw
    if m06_raw is None:
        m06_state_path = M04_ROOT.parent / "M06_Monitor" / "memory" / "cycle_state.json"
        if m06_state_path.exists():
            try:
                m06_state = json.loads(m06_state_path.read_text(encoding="utf-8"))
                m06_raw = str(m06_state.get("last_regime", "")).strip().lower() or None
            except (OSError, json.JSONDecodeError):
                pass

    m06_mapped = _M06_REGIME_MAP.get(str(m06_raw or "").lower()) if m06_raw else None

    conflict = bool(m02_val and m06_mapped and m02_val != m06_mapped)
    if m02_val and m06_mapped:
        if conflict:
            if is_intraday:
                chosen = m06_mapped
                authority = "M06_MONITOR_INTRADAY"
            else:
                chosen = m02_val
                authority = "M02_ANALYZER_AFTER_HOURS"
        else:
            chosen = m06_mapped if is_intraday else m02_val
            authority = "M02_M06_ALIGNED"
    elif m06_mapped and is_intraday:
        chosen = m06_mapped
        authority = "M06_MONITOR_INTRADAY"
    elif m02_val:
        chosen = m02_val
        authority = "M02_ANALYZER_AFTER_HOURS"
    elif m06_mapped:
        chosen = m06_mapped
        authority = "M06_MONITOR_FALLBACK"
    else:
        return {
            "found": False,
            "m02_directive": m02_val,
            "m06_directive_raw": m06_raw,
            "m06_directive": m06_mapped,
            "conflict_detected": False,
            "priority_authority": "NONE",
            **market_ctx,
        }

    return {
        "found": True,
        "regime": chosen,
        "source": authority,
        "data_origin": "LIVE",
        "m02_directive": m02_val,
        "m06_directive_raw": m06_raw,
        "m06_directive": m06_mapped,
        "conflict_detected": conflict,
        "priority_authority": authority,
        **market_ctx,
    }


def detect_current_regime(regime_override: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Always consult M02 + M06 simultaneously (after-hours: M02 wins; intraday: M06 wins)."""
    if regime_override:
        return {"regime": regime_override.upper(), "source": "user_override", "data_origin": "LIVE"}
    dual = resolve_m02_m06_directive(now=now)
    if dual.get("found"):
        return dual

    m04_scripts = M04_ROOT / "scripts"
    if m04_scripts.exists() and str(m04_scripts) not in sys.path:
        sys.path.insert(0, str(m04_scripts))
    try:
        from m04_core.m01_data_provider import fetch_m01_market_series
        from m04_core.regime_detector import detect_regime

        bars, origin = fetch_m01_market_series(source="auto")
        if bars:
            closes = [float(b.close) for b in bars]
            if len(closes) >= 20:
                res = detect_regime(closes)
                regime = res.get("regime", "SIDEWAYS") if isinstance(res, dict) else str(res)
                return {
                    "regime": str(regime).upper(),
                    "source": f"m04_regime_detector:{origin}",
                    "data_origin": origin,
                }
    except Exception:
        pass

    return {"regime": "SIDEWAYS", "source": "fallback_default", "data_origin": "FALLBACK"}


def _score_strategy(
    ev: dict[str, Any],
    current_regime: str,
    live_overrides: dict[str, Any],
) -> tuple[float, str]:
    sid = ev.get("strategy_id", "")
    verdict = ev.get("verdict", "WATCH")
    base_mult = VERDICT_MULTIPLIER.get(verdict, 0.35)

    # M05 live evaluation takes strict priority over M04 paper evaluation
    override = live_overrides.get(sid)
    priority_note = "M04_PAPER"
    if override:
        priority_note = f"M05_LIVE_OVERRIDE({override.get('status', 'WATCH')})"
        live_status = override.get("status", "WATCH")
        if live_status == "RETIRE":
            return 0.0, priority_note
        if live_status == "WIN":
            base_mult = max(base_mult, 0.85) * 1.20
        elif live_status == "LOSS":
            base_mult = base_mult * 0.50

    if base_mult <= 0:
        return 0.0, priority_note

    favorable = [r.upper() for r in ev.get("favorable_regimes", [])]
    unfavorable = [r.upper() for r in ev.get("unfavorable_regimes", [])]

    regime_bonus = 0.0
    if current_regime in favorable:
        regime_bonus += 0.40
    elif current_regime in unfavorable:
        regime_bonus -= 0.30

    # Look up matching scenario Sharpe in M04 scenario_results
    scenario_sharpe = float(ev.get("rep_avg_sharpe", 0.0))
    for sr in ev.get("scenario_results", []):
        if str(sr.get("regime", "")).upper() == current_regime:
            scenario_sharpe = float(sr.get("sharpe", scenario_sharpe))
            break

    sharpe_factor = max(0.25, min(1.50, 1.0 + scenario_sharpe * 0.20))
    raw_score = max(0.05, (base_mult + regime_bonus) * sharpe_factor)
    return round(raw_score, 4), priority_note


def estimate_required_capital(regime_override: str | None = None) -> dict[str, Any]:
    """Calculate required capital and generate a deposit request for the user."""
    ensure_dirs()
    m04 = _load_latest_m04_evaluation()
    live_overrides = _load_live_overrides()
    regime_info = detect_current_regime(regime_override)
    current_regime = regime_info["regime"]

    candidates: list[dict[str, Any]] = []
    subtotal_krw = 0.0
    for ev in m04.get("evaluations", []):
        sid = ev.get("strategy_id", "")
        group = ev.get("parent_group", sid.split("_")[0] if "_" in sid else "SM01")
        score, source_priority = _score_strategy(ev, current_regime, live_overrides)
        if score <= 0:
            continue
        base_unit = BASE_STRATEGY_UNITS_KRW.get(group, 2_000_000)
        # Scale base unit by normalized confidence (min 0.5x for IMPROVE/pilot)
        needed = round(base_unit * max(0.50, min(1.25, score)), -4)
        subtotal_krw += needed
        candidates.append(
            {
                "strategy_id": sid,
                "parent_group": group,
                "m04_verdict": ev.get("verdict"),
                "priority_source": source_priority,
                "score": score,
                "estimated_capital_krw": int(needed),
            }
        )

    if subtotal_krw == 0:
        subtotal_krw = 5_000_000.0

    cash_ratio = max(DEFAULT_CASH_BUFFER_RATIO, REGIME_CASH_FLOOR.get(current_regime, 0.15))
    cash_buffer_krw = round(subtotal_krw * cash_ratio, -4)
    cost_reserve_krw = round(subtotal_krw * DEFAULT_COST_RESERVE_RATIO, -4)
    total_required_krw = int(subtotal_krw + cash_buffer_krw + cost_reserve_krw)

    now = datetime.now().strftime("%Y-%m-%d")
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "current_regime": current_regime,
        "regime_source": regime_info["source"],
        "strategy_subtotal_krw": int(subtotal_krw),
        "cash_buffer_krw": int(cash_buffer_krw),
        "cash_buffer_ratio": cash_ratio,
        "cost_reserve_krw": int(cost_reserve_krw),
        "total_required_krw": total_required_krw,
        "candidates": candidates,
        "status": "AWAITING_USER_DEPOSIT_FEEDBACK",
    }
    (STATE_DIR / "deposit_request.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 투자 자금 입금 요청서 ({now})",
        "",
        f"- **현재 시장 국면**: `{current_regime}` ({regime_info['source']})",
        f"- **요청 총 입금액**: **{total_required_krw:,} KRW**",
        f"  - 전략 운용 자본 합계: {int(subtotal_krw):,} KRW",
        f"  - 현금 버퍼 ({int(cash_ratio * 100)}%): {int(cash_buffer_krw):,} KRW",
        f"  - 수수료·세금 예비비 (2%): {int(cost_reserve_krw):,} KRW",
        "",
        "## 전략별 산정 내역",
        "| 전략 ID | 그룹 | M04 판정 | 평가 우선순위 | 스코어 | 산정 금액(KRW) |",
        "| :--- | :--- | :--- | :--- | ---: | ---: |",
    ]
    for c in candidates:
        lines.append(
            f"| {c['strategy_id']} | {c['parent_group']} | {c['m04_verdict']} | {c['priority_source']} | {c['score']:.2f} | {c['estimated_capital_krw']:,} |"
        )
    lines.extend(["", "> 입금 완료 후 실제 입금 금액과 함께 피드백을 전달해 주세요."])
    (REPORTS_DIR / f"deposit_request_{now}.md").write_text("\n".join(lines), encoding="utf-8")
    return payload


def confirm_deposit(
    confirmed: bool,
    actual_amount_krw: float,
    note: str = "",
) -> dict[str, Any]:
    """Record user deposit feedback and actual confirmed capital in the deposit ledger."""
    ensure_dirs()
    ledger_path = STATE_DIR / "deposit_ledger.json"
    if ledger_path.exists():
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    else:
        ledger = {"total_confirmed_krw": 0.0, "entries": []}

    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "confirmed": bool(confirmed),
        "actual_amount_krw": float(actual_amount_krw) if confirmed else 0.0,
        "note": note,
    }
    ledger["entries"].append(entry)
    if confirmed and actual_amount_krw > 0:
        ledger["total_confirmed_krw"] = float(ledger.get("total_confirmed_krw", 0.0)) + float(actual_amount_krw)
    ledger["last_updated"] = entry["timestamp"]

    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    return ledger


def allocate_capital(regime_override: str | None = None, data_origin: str | None = None) -> dict[str, Any]:
    """Allocate confirmed capital across strategies based on M04 + current regime + M05 live priority."""
    ensure_dirs()
    if data_origin is not None:
        guard_execution_data_origin(data_origin, context="M05.allocate_capital")
    ledger_path = STATE_DIR / "deposit_ledger.json"
    if not ledger_path.exists():
        raise RuntimeError("Deposit ledger not found. Run confirm-deposit first after user feedback.")
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    total_capital = float(ledger.get("total_confirmed_krw", 0.0))
    if total_capital <= 0:
        raise RuntimeError("Confirmed capital is 0 KRW. Confirm a positive deposit first.")

    m04 = _load_latest_m04_evaluation()
    live_overrides = _load_live_overrides()
    regime_info = detect_current_regime(regime_override)
    current_regime = regime_info["regime"]

    cash_ratio = max(DEFAULT_CASH_BUFFER_RATIO, REGIME_CASH_FLOOR.get(current_regime, 0.15))
    investable_capital = total_capital * (1.0 - cash_ratio - DEFAULT_COST_RESERVE_RATIO)
    cash_reserve_krw = total_capital - investable_capital

    scored: list[dict[str, Any]] = []
    for ev in m04.get("evaluations", []):
        sid = ev.get("strategy_id", "")
        score, priority_source = _score_strategy(ev, current_regime, live_overrides)
        if score <= 0:
            continue
        scored.append(
            {
                "strategy_id": sid,
                "parent_group": ev.get("parent_group", ""),
                "m04_verdict": ev.get("verdict"),
                "priority_source": priority_source,
                "score": score,
            }
        )

    total_score = sum(item["score"] for item in scored) or 1.0
    # Capital-tiered strategy selection:
    # For < 10M KRW, concentrate into top diverse strategies (>= 1M KRW each) instead of 15-way dilution.
    allocation_mode = "FULL_DIVERSIFIED"
    selected = scored
    if total_capital < 10_000_000 and len(scored) > 3:
        allocation_mode = "CONCENTRATED_SMALL_CAP"
        max_slots = max(2, min(4, int(investable_capital // 1_000_000)))
        # Pick highest-scoring strategy per parent_group first for diversity, then fill remaining slots
        by_group: dict[str, list[dict[str, Any]]] = {}
        for item in sorted(scored, key=lambda x: x["score"], reverse=True):
            by_group.setdefault(item["parent_group"], []).append(item)
        # Prioritize SM01 (Equity), SM02 (Macro), SM05 (Income), SM04 (Quant), SM03 (Event)
        picked: list[dict[str, Any]] = []
        for grp in ("SM01", "SM02", "SM05", "SM04", "SM03"):
            if grp in by_group and len(picked) < max_slots:
                picked.append(by_group[grp][0])
        selected = picked
        total_score = sum(item["score"] for item in selected) or 1.0

    # Apply single-strategy max weight cap (35% of total capital)
    max_cap_krw = total_capital * MAX_SINGLE_STRATEGY_WEIGHT
    allocations: list[dict[str, Any]] = []
    allocated_sum = 0.0
    for item in selected:
        raw_share = investable_capital * (item["score"] / total_score)
        capped = min(raw_share, max_cap_krw)
        amount_krw = round(capped, -3)
        allocated_sum += amount_krw
        allocations.append(
            {
                **item,
                "weight_pct": round((amount_krw / total_capital) * 100, 2),
                "allocated_krw": int(amount_krw),
            }
        )

    unallocated_to_cash = max(0.0, total_capital - allocated_sum)
    now = datetime.now().strftime("%Y-%m-%d")
    plan = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "allocation_mode": allocation_mode,
        "total_confirmed_krw": int(total_capital),
        "current_regime": current_regime,
        "regime_source": regime_info["source"],
        "m02_directive": regime_info.get("m02_directive"),
        "m06_directive": regime_info.get("m06_directive"),
        "conflict_detected": bool(regime_info.get("conflict_detected", False)),
        "priority_authority": regime_info.get("priority_authority", regime_info["source"]),
        "active_markets": regime_info.get("active_markets", []),
        "open_markets": regime_info.get("open_markets", []),
        "cash_reserve_krw": int(unallocated_to_cash),
        "cash_reserve_pct": round((unallocated_to_cash / total_capital) * 100, 2),
        "allocated_total_krw": int(allocated_sum),
        "allocations": sorted(allocations, key=lambda x: x["allocated_krw"], reverse=True),
    }
    (STATE_DIR / "allocation_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 전략별 자본 배분 계획 ({now})",
        "",
        f"- **확인된 총 자본**: {int(total_capital):,} KRW",
        f"- **적용 시장 국면**: `{current_regime}` ({regime_info['source']})",
        f"- **현금 유보금**: {int(unallocated_to_cash):,} KRW ({plan['cash_reserve_pct']}%)",
        "",
        "| 전략 ID | M04 판정 | 평가 우선순위 | 비중(%) | 할당 금액(KRW) |",
        "| :--- | :--- | :--- | ---: | ---: |",
    ]
    for a in plan["allocations"]:
        lines.append(
            f"| {a['strategy_id']} | {a['m04_verdict']} | {a['priority_source']} | {a['weight_pct']:.2f}% | {a['allocated_krw']:,} |"
        )
    (REPORTS_DIR / f"allocation_{now}.md").write_text("\n".join(lines), encoding="utf-8")
    return plan
