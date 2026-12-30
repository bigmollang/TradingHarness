"""Shared technical and statistical indicators for M04_PaperTrading."""

from __future__ import annotations

import math
from typing import Sequence


def sma(values: Sequence[float], window: int) -> float:
    """Simple moving average of trailing `window` elements."""
    n = max(1, min(window, len(values)))
    return sum(values[-n:]) / n


def realized_volatility(values: Sequence[float], window: int = 20, default: float = 0.0) -> float:
    """Annualized realized volatility from trailing `window` returns."""
    if len(values) < window + 1 or window < 2:
        return default
    sample = values[-(window + 1) :]
    rets = [(sample[i] / sample[i - 1]) - 1.0 for i in range(1, len(sample)) if sample[i - 1] > 0]
    if len(rets) < 2:
        return default
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252.0)


def rsi(values: Sequence[float], window: int = 14) -> float:
    """Simple average RSI over trailing `window` periods."""
    if len(values) < window + 1 or window <= 0:
        return 50.0
    deltas = [values[i] - values[i - 1] for i in range(len(values) - window, len(values))]
    gains = sum(d for d in deltas if d > 0) / window
    losses = sum(-d for d in deltas if d < 0) / window
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100.0 - (100.0 / (1.0 + rs))


def bollinger_pct_b(values: Sequence[float], window: int = 20) -> float:
    """Bollinger Band %B = (Price - Lower) / (Upper - Lower)."""
    if len(values) < window or window < 2:
        return 0.5
    sample = values[-window:]
    mid = sum(sample) / window
    var = sum((p - mid) ** 2 for p in sample) / max(1, window - 1)
    std = math.sqrt(var)
    if std <= 1e-12:
        return 0.5
    upper = mid + 2.0 * std
    lower = mid - 2.0 * std
    return (values[-1] - lower) / (upper - lower)
