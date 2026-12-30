"""M05_InvestmentExecutor core package."""

from .brokerage_client import KISOrderClient, compute_exit_levels, execute_trades, sync_exit_orders
from .exit_level_resolver import resolve_dynamic_exit_levels
from .capital_allocator import (
    allocate_capital,
    confirm_deposit,
    detect_current_regime,
    estimate_required_capital,
)
from .config import (
    DEFAULT_EARNED_INCOME_KRW,
    M01_ROOT,
    M03_ROOT,
    M04_ROOT,
    M05_ROOT,
    REPORTS_DIR,
    STATE_DIR,
    check_brokerage_env,
    ensure_dirs,
)
from .monthly_evaluator import evaluate_month
from .tax_and_fee import calculate_monthly_tax_summary, calculate_trade_cost

__all__ = [
    "DEFAULT_EARNED_INCOME_KRW",
    "KISOrderClient",
    "M01_ROOT",
    "M03_ROOT",
    "M04_ROOT",
    "M05_ROOT",
    "REPORTS_DIR",
    "STATE_DIR",
    "allocate_capital",
    "calculate_monthly_tax_summary",
    "calculate_trade_cost",
    "check_brokerage_env",
    "compute_exit_levels",
    "confirm_deposit",
    "detect_current_regime",
    "ensure_dirs",
    "estimate_required_capital",
    "evaluate_month",
    "execute_trades",
    "resolve_dynamic_exit_levels",
    "sync_exit_orders",
]
