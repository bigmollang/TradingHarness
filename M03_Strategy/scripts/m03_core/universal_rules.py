"""Universal Investment Rules (Universal_Investment_Rules.md) implementation.

Provides risk management, MDD circuit breaker, volatility-based position sizing,
transaction cost adjustment, and liquidity cap checks common across all M03 strategies.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sys
from typing import Any


@dataclass(frozen=True)
class RiskConfig:
    """Common portfolio risk and execution cost parameters."""

    nav: float = 100_000_000.0  # Portfolio Net Asset Value (e.g., KRW or USD)
    max_risk_pct: float = 0.01  # 0.5% ~ 2.0% per trade
    mdd_limit_pct: float = -0.15  # -10% ~ -15% portfolio MDD limit
    fee_bps: float = 1.5  # One-way brokerage fee in bps (0.015%)
    tax_bps: float = 18.0  # Sell-side transaction tax in bps (0.18% KR stock)
    slippage_bps: float = 10.0  # Expected one-way slippage in bps (0.10%)
    max_adtv_pct: float = 0.05  # Max 5% of Average Daily Trading Value
    min_rr_ratio: float = 1.5  # Minimum Risk/Reward ratio


def check_mdd_circuit_breaker(
    current_drawdown_pct: float,
    mdd_limit_pct: float = -0.15,
) -> dict[str, Any]:
    """Evaluate portfolio drawdown against MDD limit and return exposure multiplier."""
    if current_drawdown_pct <= mdd_limit_pct:
        return {
            "status": "BREACHED",
            "exposure_multiplier": 0.25,
            "action": "Halt new risk-on entries and mechanically deleverage to 25%.",
        }
    warning_threshold = mdd_limit_pct * 0.7
    if current_drawdown_pct <= warning_threshold:
        return {
            "status": "WARNING",
            "exposure_multiplier": 0.50,
            "action": "Reduce new position sizes by 50% until drawdown recovers.",
        }
    return {
        "status": "NORMAL",
        "exposure_multiplier": 1.0,
        "action": "Normal position sizing allowed.",
    }


def volatility_position_size(
    nav: float,
    max_risk_pct: float,
    entry_price: float,
    stop_price: float | None = None,
    atr_value: float | None = None,
    atr_multiplier: float = 2.0,
    max_weight: float = 0.20,
) -> dict[str, Any]:
    """Compute position size from max portfolio risk and stop distance (or ATR)."""
    if nav <= 0 or entry_price <= 0:
        raise ValueError("nav and entry_price must be positive.")

    risk_budget = nav * max_risk_pct
    if stop_price is not None and stop_price < entry_price:
        risk_per_share = entry_price - stop_price
        stop_source = "explicit_stop"
    elif atr_value is not None and atr_value > 0:
        risk_per_share = atr_value * atr_multiplier
        stop_price = max(0.0, entry_price - risk_per_share)
        stop_source = f"atr_{atr_multiplier}x"
    else:
        # Default fallback: 8% stop distance if neither stop nor ATR is supplied
        risk_per_share = entry_price * 0.08
        stop_price = entry_price * 0.92
        stop_source = "default_8pct_stop"

    raw_shares = risk_budget / risk_per_share
    raw_value = raw_shares * entry_price
    capped_value = min(raw_value, nav * max_weight)
    final_shares = int(capped_value // entry_price)
    final_value = final_shares * entry_price

    return {
        "risk_budget": round(risk_budget, 2),
        "stop_price": round(stop_price, 4),
        "stop_source": stop_source,
        "risk_per_share": round(risk_per_share, 4),
        "shares": final_shares,
        "position_value": round(final_value, 2),
        "weight_pct": round((final_value / nav) * 100.0, 2),
    }


def check_liquidity_limit(
    position_value: float,
    adtv: float | None,
    max_adtv_pct: float = 0.05,
) -> dict[str, Any]:
    """Verify position size does not exceed max_adtv_pct of Average Daily Trading Value."""
    if adtv is None or adtv <= 0:
        return {
            "within_limit": True,
            "max_allowed_value": None,
            "adtv_usage_pct": None,
            "note": "ADTV not provided; liquidity check skipped.",
        }
    max_allowed = adtv * max_adtv_pct
    usage_pct = (position_value / adtv) * 100.0
    return {
        "within_limit": position_value <= max_allowed,
        "max_allowed_value": round(max_allowed, 2),
        "adtv_usage_pct": round(usage_pct, 4),
        "note": "OK" if position_value <= max_allowed else f"Exceeds {max_adtv_pct*100:.1f}% ADTV cap.",
    }


def compute_net_return(
    gross_return_pct: float,
    fee_bps: float = 1.5,
    tax_bps: float = 18.0,
    slippage_bps: float = 10.0,
    round_trip: bool = True,
) -> dict[str, float]:
    """Deduct fees, transaction taxes, and slippage from gross return (%)."""
    multiplier = 2.0 if round_trip else 1.0
    total_cost_bps = (fee_bps * multiplier) + tax_bps + (slippage_bps * multiplier)
    total_cost_pct = total_cost_bps / 100.0
    net_return_pct = gross_return_pct - total_cost_pct
    return {
        "gross_return_pct": round(gross_return_pct, 4),
        "total_cost_pct": round(total_cost_pct, 4),
        "net_return_pct": round(net_return_pct, 4),
    }


def evaluate_trade_plan(
    ticker: str,
    entry_price: float,
    target_price: float,
    stop_price: float | None = None,
    atr_value: float | None = None,
    adtv: float | None = None,
    current_drawdown_pct: float = 0.0,
    config: RiskConfig | None = None,
    max_weight: float = 0.20,
) -> dict[str, Any]:
    """Run all universal investment rule checks for a candidate trade."""
    cfg = config or RiskConfig()
    warnings: list[str] = []

    if not (0.005 <= cfg.max_risk_pct <= 0.02):
        warnings.append(
            f"max_risk_pct ({cfg.max_risk_pct*100:.2f}%) is outside recommended 0.5%-2.0% band."
        )

    mdd_check = check_mdd_circuit_breaker(current_drawdown_pct, cfg.mdd_limit_pct)
    if mdd_check["status"] != "NORMAL":
        warnings.append(mdd_check["action"])

    sizing = volatility_position_size(
        nav=cfg.nav,
        max_risk_pct=cfg.max_risk_pct * mdd_check["exposure_multiplier"],
        entry_price=entry_price,
        stop_price=stop_price,
        atr_value=atr_value,
        max_weight=max_weight * mdd_check["exposure_multiplier"],
    )

    eff_stop = sizing["stop_price"]
    downside = entry_price - eff_stop
    upside = target_price - entry_price
    rr_ratio = (upside / downside) if downside > 0 else 0.0
    if rr_ratio < cfg.min_rr_ratio:
        warnings.append(f"Risk/Reward ({rr_ratio:.2f}) is below minimum {cfg.min_rr_ratio:.2f}.")

    gross_ret_pct = ((target_price / entry_price) - 1.0) * 100.0
    net_ret = compute_net_return(
        gross_ret_pct,
        fee_bps=cfg.fee_bps,
        tax_bps=cfg.tax_bps,
        slippage_bps=cfg.slippage_bps,
    )
    if net_ret["net_return_pct"] <= 0:
        warnings.append("Net expected return after fees/tax/slippage is non-positive.")

    liq = check_liquidity_limit(sizing["position_value"], adtv, cfg.max_adtv_pct)
    if not liq["within_limit"] and liq["max_allowed_value"] is not None:
        warnings.append(liq["note"])
        capped_shares = int(liq["max_allowed_value"] // entry_price)
        sizing["shares"] = min(sizing["shares"], capped_shares)
        sizing["position_value"] = round(sizing["shares"] * entry_price, 2)
        sizing["weight_pct"] = round((sizing["position_value"] / cfg.nav) * 100.0, 2)

    approved = (
        mdd_check["status"] != "BREACHED"
        and rr_ratio >= cfg.min_rr_ratio
        and net_ret["net_return_pct"] > 0
        and sizing["shares"] > 0
    )

    return {
        "ticker": ticker,
        "approved": approved,
        "mdd_status": mdd_check["status"],
        "exposure_multiplier": mdd_check["exposure_multiplier"],
        "risk_reward_ratio": round(rr_ratio, 2),
        "net_expected_return": net_ret,
        "sizing": sizing,
        "liquidity": liq,
        "warnings": warnings,
    }


def _get_m01_market_status(market: str, now: datetime | None = None) -> dict[str, Any]:
    """Import and invoke M01_Scraper.scrapers.market_hours.get_market_status."""
    m01_root = Path(__file__).resolve().parent.parent.parent.parent / "M01_Scraper"
    if m01_root.exists() and str(m01_root) not in sys.path:
        sys.path.insert(0, str(m01_root))
    from scrapers.market_hours import get_market_status

    return get_market_status(market, now=now)


def plan_reserved_order_with_reevaluation(
    *,
    ticker: str,
    market: str,
    side: str,
    qty: int,
    reference_price: float,
    target_price: float,
    stop_price: float | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Plan an immediate or reserved order across all M03 strategies.

    If the target market is currently closed, schedules a reservation for
    next_open_kst and marks requires_pre_execution_reevaluation=True so the
    ticker's evaluation is re-run immediately before final execution.
    """
    status = _get_m01_market_status(market, now=now)
    is_open = bool(status.get("is_regular_open"))
    return {
        "ticker": ticker,
        "market": status["market"],
        "side": side.upper(),
        "qty": qty,
        "reference_price": reference_price,
        "target_price": target_price,
        "stop_price": stop_price,
        "market_session": status["session"],
        "execution_mode": "IMMEDIATE" if is_open else "RESERVE",
        "scheduled_open_kst": status["next_open_kst"],
        "requires_pre_execution_reevaluation": not is_open,
        "status": "READY_FOR_EXECUTION" if is_open else "PENDING_PRE_OPEN_REEVALUATION",
    }


def reevaluate_before_execution(
    reservation: dict[str, Any],
    *,
    latest_price: float,
    latest_target_price: float,
    latest_stop_price: float | None = None,
    thesis_still_valid: bool = True,
    max_price_drift_pct: float = 5.0,
    current_drawdown_pct: float = 0.0,
    config: RiskConfig | None = None,
) -> dict[str, Any]:
    """Re-run ticker evaluation right before reserved order execution.

    Approves FINAL_EXECUTE only if thesis remains valid, price drift is within
    tolerance, and Universal Rules (MDD, R/R, net expected return) still pass.
    Otherwise returns CANCEL_RESERVATION.
    """
    cfg = config or RiskConfig()
    ref_price = float(reservation["reference_price"])
    drift_pct = abs((latest_price - ref_price) / ref_price) * 100.0 if ref_price > 0 else 0.0

    reasons: list[str] = []
    if not thesis_still_valid:
        reasons.append("Investment thesis invalidated during pre-open re-evaluation.")
    if drift_pct > max_price_drift_pct:
        reasons.append(f"Price drift {drift_pct:.2f}% exceeds max {max_price_drift_pct:.2f}%.")

    trade_eval = evaluate_trade_plan(
        ticker=reservation["ticker"],
        entry_price=latest_price,
        target_price=latest_target_price,
        stop_price=latest_stop_price if latest_stop_price is not None else reservation.get("stop_price"),
        current_drawdown_pct=current_drawdown_pct,
        config=cfg,
    )
    if not trade_eval["approved"]:
        reasons.extend(trade_eval.get("warnings", []) or ["Universal trade rules not satisfied."])

    final_approved = thesis_still_valid and drift_pct <= max_price_drift_pct and trade_eval["approved"]
    return {
        "ticker": reservation["ticker"],
        "decision": "FINAL_EXECUTE" if final_approved else "CANCEL_RESERVATION",
        "approved": final_approved,
        "latest_price": latest_price,
        "price_drift_pct": round(drift_pct, 2),
        "trade_evaluation": trade_eval,
        "reasons": reasons,
    }


def compute_partial_exit_plan(
    *,
    entry_price: float,
    qty: int,
    stop_loss_price: float,
    take_profit_price: float,
    tick_round_fn: Any | None = None,
) -> dict[str, Any]:
    """Compute M03 Section 8 partial scale-out & short-term shock de-risking plan.

    - TP1 (50% of qty): midpoint between entry and take_profit_price
    - TP2 (remaining qty): take_profit_price (trailing stop moves to breakeven after TP1)
    - SL1 (40% of qty): midpoint between entry and stop_loss_price (short-term shock defense)
    - SL2 (remaining qty): stop_loss_price
    """
    _round = tick_round_fn or (lambda p: round(p, 4))
    tp1_price = float(_round((entry_price + take_profit_price) / 2.0))
    tp2_price = float(_round(take_profit_price))
    sl1_price = float(_round((entry_price + stop_loss_price) / 2.0))
    sl2_price = float(_round(stop_loss_price))

    if qty <= 1:
        tp1_qty, tp2_qty = 0, max(0, qty)
        sl1_qty, sl2_qty = 0, max(0, qty)
    else:
        tp1_qty = qty // 2
        tp2_qty = qty - tp1_qty
        sl1_qty = max(1, int(round(qty * 0.40)))
        if sl1_qty >= qty:
            sl1_qty = qty - 1
        sl2_qty = qty - sl1_qty

    return {
        "tp1_price": tp1_price,
        "tp1_qty": tp1_qty,
        "tp2_price": tp2_price,
        "tp2_qty": tp2_qty,
        "partial_sl_price": sl1_price,
        "partial_sl_qty": sl1_qty,
        "final_sl_price": sl2_price,
        "final_sl_qty": sl2_qty,
        "trailing_stop_after_tp1": "BREAKEVEN",
    }


def update_daily_close_exit_levels(
    current_plan: dict[str, Any],
    *,
    latest_close: float,
    high_since_entry: float | None = None,
    stop_loss_pct: float = 8.0,
    tick_round_fn: Any | None = None,
) -> dict[str, Any]:
    """Ratchet SL1/SL2 upward based on daily close and high-water mark (never lowers stops)."""
    _round = tick_round_fn or (lambda p: round(p, 4))
    prev_high = float(current_plan.get("high_since_entry", latest_close))
    new_high = max(prev_high, float(high_since_entry or latest_close), float(latest_close))

    abs_sl_pct = abs(float(stop_loss_pct))
    cand_sl1 = float(_round(new_high * (1.0 - (abs_sl_pct * 0.5) / 100.0)))
    cand_sl2 = float(_round(new_high * (1.0 - abs_sl_pct / 100.0)))

    prev_sl1 = float(current_plan.get("partial_sl_price", 0.0))
    prev_sl2 = float(current_plan.get("final_sl_price", 0.0))

    new_sl1 = max(prev_sl1, cand_sl1)
    new_sl2 = max(prev_sl2, cand_sl2)

    updated = dict(current_plan)
    updated["partial_sl_price"] = new_sl1
    updated["final_sl_price"] = new_sl2
    updated["high_since_entry"] = round(new_high, 4)
    updated["last_close"] = round(float(latest_close), 4)
    updated["ratchet_moved"] = (new_sl1 > prev_sl1) or (new_sl2 > prev_sl2)
    return updated
