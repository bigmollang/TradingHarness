"""Technical, statistical, and performance indicators for M03_Strategy."""

from __future__ import annotations

import math
from typing import Sequence


def sma(values: Sequence[float], window: int) -> float | None:
    """Simple moving average of the trailing `window` elements."""
    if window <= 0 or len(values) < window:
        return None
    return sum(values[-window:]) / window


def daily_returns(prices: Sequence[float]) -> list[float]:
    """Compute simple period-over-period returns."""
    if len(prices) < 2:
        return []
    return [(prices[i] / prices[i - 1]) - 1.0 for i in range(1, len(prices)) if prices[i - 1] > 0]


def realized_volatility(
    prices: Sequence[float],
    window: int = 20,
    annualization: int = 252,
) -> float | None:
    """Annualized realized volatility from trailing `window` returns."""
    rets = daily_returns(prices)
    if len(rets) < window or window < 2:
        return None
    sample = rets[-window:]
    mean = sum(sample) / len(sample)
    var = sum((r - mean) ** 2 for r in sample) / (len(sample) - 1)
    return math.sqrt(var) * math.sqrt(annualization)


def atr(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    window: int = 14,
) -> float | None:
    """Average True Range over trailing `window` bars."""
    n = min(len(highs), len(lows), len(closes))
    if n < window + 1 or window <= 0:
        return None
    trs: list[float] = []
    for i in range(1, n):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        trs.append(tr)
    return sum(trs[-window:]) / window


def rsi(prices: Sequence[float], window: int = 14) -> float | None:
    """Wilder-style simple average RSI over trailing `window` periods."""
    if len(prices) < window + 1 or window <= 0:
        return None
    deltas = [prices[i] - prices[i - 1] for i in range(len(prices) - window, len(prices))]
    gains = [d for d in deltas if d > 0]
    losses = [-d for d in deltas if d < 0]
    avg_gain = sum(gains) / window
    avg_loss = sum(losses) / window
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def bollinger_pct_b(
    prices: Sequence[float],
    window: int = 20,
    num_std: float = 2.0,
) -> float | None:
    """Bollinger Band %B = (Price - Lower) / (Upper - Lower)."""
    if len(prices) < window or window < 2:
        return None
    sample = prices[-window:]
    mid = sum(sample) / window
    var = sum((p - mid) ** 2 for p in sample) / (window - 1)
    std = math.sqrt(var)
    if std == 0:
        return 0.5
    upper = mid + num_std * std
    lower = mid - num_std * std
    return (prices[-1] - lower) / (upper - lower)


def max_drawdown(equity_curve: Sequence[float]) -> float:
    """Maximum drawdown (negative fraction, e.g., -0.15 for -15%)."""
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    mdd = 0.0
    for val in equity_curve:
        if val > peak:
            peak = val
        if peak > 0:
            dd = (val / peak) - 1.0
            if dd < mdd:
                mdd = dd
    return mdd


def cagr(equity_curve: Sequence[float], periods_per_year: int = 252) -> float:
    """Compound Annual Growth Rate from an equity curve."""
    if len(equity_curve) < 2 or equity_curve[0] <= 0 or equity_curve[-1] <= 0:
        return 0.0
    years = (len(equity_curve) - 1) / periods_per_year
    if years <= 0:
        return 0.0
    return (equity_curve[-1] / equity_curve[0]) ** (1.0 / years) - 1.0


def sharpe_ratio(
    returns: Sequence[float],
    rf_annual: float = 0.03,
    periods_per_year: int = 252,
) -> float:
    """Annualized Sharpe ratio from periodic returns."""
    if len(returns) < 2:
        return 0.0
    rf_period = rf_annual / periods_per_year
    excess = [r - rf_period for r in returns]
    mean = sum(excess) / len(excess)
    var = sum((r - mean) ** 2 for r in excess) / (len(excess) - 1)
    std = math.sqrt(var)
    if std == 0:
        return 0.0
    return (mean / std) * math.sqrt(periods_per_year)


def zscore_map(values: dict[str, float], higher_is_better: bool = True) -> dict[str, float]:
    """Cross-sectional z-score normalization across a dictionary of asset metrics."""
    if not values:
        return {}
    vals = list(values.values())
    mean = sum(vals) / len(vals)
    if len(vals) < 2:
        return {k: 0.0 for k in values}
    var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
    std = math.sqrt(var)
    if std == 0:
        return {k: 0.0 for k in values}
    sign = 1.0 if higher_is_better else -1.0
    return {k: sign * ((v - mean) / std) for k, v in values.items()}
