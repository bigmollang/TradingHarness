"""Core data models for M04_PaperTrading."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

VALID_DATA_ORIGINS: frozenset[str] = frozenset({"LIVE", "CACHE", "SYNTHETIC", "FALLBACK"})
EXECUTION_BLOCKED_ORIGINS: frozenset[str] = frozenset({"SYNTHETIC", "FALLBACK"})


class DataOriginError(ValueError):
    """Raised when a bar/record has an invalid or disallowed data_origin."""


def validate_data_origin(origin: str) -> str:
    """Normalize and validate that data_origin is one of LIVE|CACHE|SYNTHETIC|FALLBACK."""
    if not isinstance(origin, str):
        raise DataOriginError(f"data_origin must be a str, got {type(origin).__name__}")
    normalized = origin.strip().upper()
    if normalized not in VALID_DATA_ORIGINS:
        raise DataOriginError(
            f"Invalid data_origin {origin!r}. Must be one of {sorted(VALID_DATA_ORIGINS)}"
        )
    return normalized


def assert_execution_eligible_origin(origin: str, context: str = "") -> str:
    """Reject SYNTHETIC or FALLBACK data_origin before live/paper execution or M06 evaluation."""
    normalized = validate_data_origin(origin)
    if normalized in EXECUTION_BLOCKED_ORIGINS:
        ctx = f" [{context}]" if context else ""
        raise DataOriginError(
            f"Blocked{ctx}: data_origin={normalized!r} is not permitted for M05 execution or M06 evaluation"
        )
    return normalized


@dataclass(frozen=True)
class MarketBar:
    """Single OHLCV + macro bar for paper trading simulation."""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    adtv: float
    fx_rate: float = 1350.0
    rate_pct: float = 3.25
    cpi_yoy: float = 2.5
    data_origin: str = "SYNTHETIC"

    def __post_init__(self) -> None:
        object.__setattr__(self, "data_origin", validate_data_origin(self.data_origin))


@dataclass(frozen=True)
class ExecutionConfig:
    """Paper trading execution, transaction cost, and risk parameters."""

    initial_cash: float = 100_000_000.0
    fee_bps: float = 1.5
    sell_tax_bps: float = 18.0
    base_slippage_bps: float = 10.0
    impact_coeff_bps: float = 50.0
    max_adtv_pct: float = 0.05
    max_position_weight: float = 0.35
    mdd_limit_pct: float = -0.15
    risk_free_rate_annual: float = 0.03


@dataclass
class Order:
    """Order generated at signal bar t, queued for t+1 execution."""

    ticker: str
    side: str  # "BUY" | "SELL"
    target_weight: float  # 0.0 ~ 1.0 of NAV
    signal_date: str
    reason: str = ""


@dataclass(frozen=True)
class Fill:
    """Executed fill record with cost breakdown."""

    date: str
    ticker: str
    side: str
    shares: int
    raw_price: float
    fill_price: float
    gross_value: float
    fee: float
    tax: float
    slippage_cost: float
    total_cost: float
    partial: bool = False
    reason: str = ""


@dataclass
class Position:
    """Open position state in the paper trading account."""

    ticker: str
    shares: int = 0
    avg_cost: float = 0.0
    realized_pnl: float = 0.0

    def market_value(self, price: float) -> float:
        return self.shares * price

    def unrealized_pnl(self, price: float) -> float:
        return (price - self.avg_cost) * self.shares if self.shares > 0 else 0.0


@dataclass(frozen=True)
class ScenarioSpec:
    """Definition of a representative, exceptional, or discovered market scenario."""

    scenario_id: str
    name: str
    category: str  # "REPRESENTATIVE" | "EXCEPTIONAL" | "DISCOVERED"
    regime: str
    description: str
    ticker: str
    data_source: str
    bars: list[MarketBar] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    data_origin: str = "SYNTHETIC"

    def __post_init__(self) -> None:
        object.__setattr__(self, "data_origin", validate_data_origin(self.data_origin))


@dataclass(frozen=True)
class PerformanceMetrics:
    """Comprehensive risk-adjusted performance metrics."""

    total_return_pct: float
    gross_return_pct: float
    cost_drag_pct: float
    cagr_pct: float
    annualized_vol_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    max_drawdown_pct: float
    max_dd_duration_days: int
    win_rate_pct: float
    profit_factor: float
    expectancy_pct: float
    var_95_pct: float
    cvar_95_pct: float
    turnover_pct: float
    trade_count: int
    rejected_or_partial_orders: int


@dataclass(frozen=True)
class BacktestResult:
    """Result of running one strategy on one scenario."""

    strategy_id: str
    scenario_id: str
    scenario_category: str
    regime: str
    data_source: str
    metrics: PerformanceMetrics
    equity_curve: list[float]
    final_nav: float
    circuit_breaker_triggered: bool
    params_used: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RegimeSnapshot:
    """Detected market regime and anomaly signals."""

    as_of_date: str
    ticker: str
    regime: str
    annualized_vol_20d: float
    annualized_vol_60d: float
    return_20d_pct: float
    drawdown_10d_pct: float
    latest_zscore: float
    bollinger_pct_b: float
    anomalies: list[str]
    data_source: str


@dataclass(frozen=True)
class TrialSchedule:
    """Calculated periodic trial cadence and current trigger status."""

    rolling_trial_days: int
    walk_forward_days: int
    rationale: str
    last_trial_date: str | None
    next_trial_due_date: str
    days_since_last: int | None
    trial_due: bool
    m03_changed: bool
    regime_anomaly_detected: bool
    should_run_now: bool
    reasons: list[str]
