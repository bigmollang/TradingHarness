"""Core package for M04_PaperTrading."""

from .lifecycle_manager import (
    EvaluationCriteria,
    StrategyEvaluation,
    evaluate_all_strategies,
    evaluate_strategy,
    identify_new_strategy_candidates,
    improve_strategy_walk_forward,
    render_evaluation_markdown,
    save_evaluation_reports,
)
from .recursive_loop import (
    LoopBreakpoints,
    audit_prior_iteration,
    render_recursive_markdown,
    run_recursive_lifecycle,
)
from .m01_data_provider import fetch_m01_market_series, generate_calibrated_bars
from .metrics import compute_performance_metrics
from .models import (
    BacktestResult,
    ExecutionConfig,
    Fill,
    MarketBar,
    Order,
    PerformanceMetrics,
    Position,
    RegimeSnapshot,
    ScenarioSpec,
    TrialSchedule,
)
from .paper_env import PaperTradingEnvironment
from .regime_detector import (
    ROLLING_TRIAL_DAYS,
    WALK_FORWARD_DAYS,
    analyze_market_regime,
    calculate_trial_cadence,
    identify_and_register_new_scenario,
    record_trial_run,
)
from .scenario_engine import (
    build_all_scenarios,
    build_exceptional_scenarios,
    build_representative_scenarios,
    load_discovered_scenarios,
    save_discovered_scenario,
)
from .strategy_adapter import (
    StrategySpec,
    build_signal_function,
    compute_m03_fingerprint,
    detect_m03_changes,
    load_m03_strategies,
)

__all__ = [
    "BacktestResult",
    "EvaluationCriteria",
    "ExecutionConfig",
    "Fill",
    "LoopBreakpoints",
    "MarketBar",
    "Order",
    "PaperTradingEnvironment",
    "PerformanceMetrics",
    "Position",
    "ROLLING_TRIAL_DAYS",
    "RegimeSnapshot",
    "ScenarioSpec",
    "StrategyEvaluation",
    "StrategySpec",
    "TrialSchedule",
    "WALK_FORWARD_DAYS",
    "analyze_market_regime",
    "audit_prior_iteration",
    "build_all_scenarios",
    "build_exceptional_scenarios",
    "build_representative_scenarios",
    "build_signal_function",
    "calculate_trial_cadence",
    "compute_m03_fingerprint",
    "compute_performance_metrics",
    "detect_m03_changes",
    "evaluate_all_strategies",
    "evaluate_strategy",
    "fetch_m01_market_series",
    "generate_calibrated_bars",
    "identify_and_register_new_scenario",
    "identify_new_strategy_candidates",
    "improve_strategy_walk_forward",
    "load_discovered_scenarios",
    "load_m03_strategies",
    "record_trial_run",
    "render_evaluation_markdown",
    "render_recursive_markdown",
    "run_recursive_lifecycle",
    "save_discovered_scenario",
    "save_evaluation_reports",
]
