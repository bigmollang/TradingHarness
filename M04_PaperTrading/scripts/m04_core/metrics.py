"""Risk-adjusted performance and tail-risk metrics for M04_PaperTrading."""

from __future__ import annotations

import math
from typing import Sequence

from .models import Fill, PerformanceMetrics


def _daily_returns(equity_curve: Sequence[float]) -> list[float]:
    if len(equity_curve) < 2:
        return []
    return [
        (equity_curve[i] / equity_curve[i - 1]) - 1.0
        for i in range(1, len(equity_curve))
        if equity_curve[i - 1] > 0
    ]


def _max_drawdown_and_duration(equity_curve: Sequence[float]) -> tuple[float, int]:
    if not equity_curve:
        return 0.0, 0
    peak = equity_curve[0]
    mdd = 0.0
    cur_dur = 0
    max_dur = 0
    for val in equity_curve:
        if val >= peak:
            peak = val
            cur_dur = 0
        else:
            cur_dur += 1
            max_dur = max(max_dur, cur_dur)
            if peak > 0:
                dd = (val / peak) - 1.0
                if dd < mdd:
                    mdd = dd
    return mdd, max_dur


def _trade_pnls_pct(fills: Sequence[Fill]) -> list[float]:
    """Pair BUY/SELL fills into round-trip return percentages."""
    open_shares = 0
    avg_cost = 0.0
    pnls: list[float] = []
    for f in fills:
        if f.side == "BUY":
            total_cost_basis = (open_shares * avg_cost) + f.gross_value + f.fee
            open_shares += f.shares
            avg_cost = total_cost_basis / open_shares if open_shares > 0 else 0.0
        elif f.side == "SELL" and open_shares > 0 and avg_cost > 0:
            net_sell_price = (f.gross_value - f.fee - f.tax) / max(1, f.shares)
            ret_pct = ((net_sell_price / avg_cost) - 1.0) * 100.0
            pnls.append(ret_pct)
            open_shares = max(0, open_shares - f.shares)
            if open_shares == 0:
                avg_cost = 0.0
    return pnls


def compute_performance_metrics(
    equity_curve: Sequence[float],
    fills: Sequence[Fill],
    total_traded_value: float,
    total_cost_paid: float,
    rejected_or_partial_orders: int,
    risk_free_rate_annual: float = 0.03,
) -> PerformanceMetrics:
    """Compute institutional paper trading metrics from equity curve and fills."""
    if len(equity_curve) < 2 or equity_curve[0] <= 0:
        return PerformanceMetrics(
            total_return_pct=0.0,
            gross_return_pct=0.0,
            cost_drag_pct=0.0,
            cagr_pct=0.0,
            annualized_vol_pct=0.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            calmar_ratio=0.0,
            max_drawdown_pct=0.0,
            max_dd_duration_days=0,
            win_rate_pct=0.0,
            profit_factor=0.0,
            expectancy_pct=0.0,
            var_95_pct=0.0,
            cvar_95_pct=0.0,
            turnover_pct=0.0,
            trade_count=len(fills),
            rejected_or_partial_orders=rejected_or_partial_orders,
        )

    start_nav = equity_curve[0]
    end_nav = equity_curve[-1]
    total_ret = (end_nav / start_nav) - 1.0
    cost_drag = total_cost_paid / start_nav
    gross_ret = total_ret + cost_drag

    n_days = max(1, len(equity_curve) - 1)
    cagr = ((end_nav / start_nav) ** (252.0 / n_days) - 1.0) if end_nav > 0 else -1.0

    rets = _daily_returns(equity_curve)
    mean_ret = sum(rets) / len(rets) if rets else 0.0
    rf_daily = risk_free_rate_annual / 252.0

    if len(rets) >= 2:
        var = sum((r - mean_ret) ** 2 for r in rets) / (len(rets) - 1)
        daily_std = math.sqrt(var)
    else:
        daily_std = 0.0

    ann_vol = daily_std * math.sqrt(252.0)
    sharpe = ((mean_ret - rf_daily) / daily_std) * math.sqrt(252.0) if daily_std > 1e-12 else 0.0

    downside = [min(0.0, r - rf_daily) for r in rets]
    downside_var = sum(d * d for d in downside) / max(1, len(downside))
    downside_std = math.sqrt(downside_var)
    sortino = ((mean_ret - rf_daily) / downside_std) * math.sqrt(252.0) if downside_std > 1e-12 else sharpe

    mdd, mdd_dur = _max_drawdown_and_duration(equity_curve)
    calmar = (cagr / abs(mdd)) if abs(mdd) > 1e-9 else 0.0

    sorted_rets = sorted(rets)
    if sorted_rets:
        var_idx = max(0, int(0.05 * len(sorted_rets)) - 1)
        var_95 = sorted_rets[var_idx] * 100.0
        tail = sorted_rets[: var_idx + 1]
        cvar_95 = (sum(tail) / len(tail)) * 100.0
    else:
        var_95 = 0.0
        cvar_95 = 0.0

    trade_pnls = _trade_pnls_pct(fills)
    if trade_pnls:
        wins = [p for p in trade_pnls if p > 0]
        losses = [p for p in trade_pnls if p <= 0]
        win_rate = (len(wins) / len(trade_pnls)) * 100.0
        sum_wins = sum(wins)
        sum_losses = abs(sum(losses))
        profit_factor = (sum_wins / sum_losses) if sum_losses > 1e-9 else (10.0 if sum_wins > 0 else 0.0)
        avg_win = sum_wins / len(wins) if wins else 0.0
        avg_loss = sum_losses / len(losses) if losses else 0.0
        wr_frac = len(wins) / len(trade_pnls)
        expectancy = (wr_frac * avg_win) - ((1.0 - wr_frac) * avg_loss)
    else:
        # Mark-to-market fallback when position is still open at end of scenario
        win_rate = 100.0 if total_ret > 0 else 0.0
        profit_factor = 2.0 if total_ret > 0 else 0.5
        expectancy = total_ret * 100.0

    avg_nav = sum(equity_curve) / len(equity_curve)
    turnover_pct = (total_traded_value / avg_nav) * 100.0 if avg_nav > 0 else 0.0

    return PerformanceMetrics(
        total_return_pct=round(total_ret * 100.0, 2),
        gross_return_pct=round(gross_ret * 100.0, 2),
        cost_drag_pct=round(cost_drag * 100.0, 2),
        cagr_pct=round(cagr * 100.0, 2),
        annualized_vol_pct=round(ann_vol * 100.0, 2),
        sharpe_ratio=round(sharpe, 3),
        sortino_ratio=round(sortino, 3),
        calmar_ratio=round(calmar, 3),
        max_drawdown_pct=round(mdd * 100.0, 2),
        max_dd_duration_days=mdd_dur,
        win_rate_pct=round(win_rate, 2),
        profit_factor=round(profit_factor, 3),
        expectancy_pct=round(expectancy, 2),
        var_95_pct=round(var_95, 2),
        cvar_95_pct=round(cvar_95, 2),
        turnover_pct=round(turnover_pct, 2),
        trade_count=len(fills),
        rejected_or_partial_orders=rejected_or_partial_orders,
    )
