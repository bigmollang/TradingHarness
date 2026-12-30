"""Core shared utilities for M03_Strategy execution scripts."""

from .universal_rules import (
    RiskConfig,
    check_liquidity_limit,
    check_mdd_circuit_breaker,
    compute_net_return,
    evaluate_trade_plan,
    volatility_position_size,
)
from .indicators import (
    atr,
    bollinger_pct_b,
    cagr,
    max_drawdown,
    realized_volatility,
    rsi,
    sharpe_ratio,
    sma,
    zscore_map,
)
from .io_utils import format_report, load_json_or_default, write_strategy_report
from .m01_m02_provider import (
    build_sm01_input,
    build_sm02_input,
    build_sm03_input,
    build_sm04_input,
    build_sm05_input,
    build_sm06_input,
)

__all__ = [
    "RiskConfig",
    "check_liquidity_limit",
    "check_mdd_circuit_breaker",
    "compute_net_return",
    "evaluate_trade_plan",
    "volatility_position_size",
    "atr",
    "bollinger_pct_b",
    "cagr",
    "max_drawdown",
    "realized_volatility",
    "rsi",
    "sharpe_ratio",
    "sma",
    "zscore_map",
    "format_report",
    "load_json_or_default",
    "write_strategy_report",
    "build_sm01_input",
    "build_sm02_input",
    "build_sm03_input",
    "build_sm04_input",
    "build_sm05_input",
    "build_sm06_input",
]
