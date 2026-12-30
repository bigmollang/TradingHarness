"""Strategy lifecycle evaluation, improvement, new candidate identification, and retirement."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .models import BacktestResult, ExecutionConfig, ScenarioSpec
from .paper_env import PaperTradingEnvironment
from .strategy_adapter import StrategySpec, build_signal_function, load_m03_strategies

M04_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = M04_ROOT / "reports"


@dataclass(frozen=True)
class EvaluationCriteria:
    """Adaptive quantitative thresholds refined across recursive iterations."""

    active_min_sharpe: float = 0.50
    watch_min_sharpe: float = 0.20
    improve_min_pf: float = 1.05
    retire_sharpe: float = -0.15
    retire_min_pf: float = 0.85
    retire_mdd_pct: float = -35.0
    active_min_win_rate_pct: float = 45.0
    active_worst_exc_mdd_pct: float = -25.0


@dataclass(frozen=True)
class StrategyEvaluation:
    """Comprehensive evaluation and lifecycle verdict for a single strategy."""

    strategy_id: str
    parent_group: str
    title: str
    verdict: str  # "ACTIVE" | "WATCH" | "IMPROVE" | "RETIRE"
    rationale: str
    rep_avg_sharpe: float
    rep_avg_return_pct: float
    rep_avg_win_rate_pct: float
    exc_worst_mdd_pct: float
    favorable_regimes: list[str]
    unfavorable_regimes: list[str]
    scenario_results: list[dict[str, Any]]
    recommended_action: str


def _classify_verdict(
    rep_results: list[BacktestResult],
    exc_results: list[BacktestResult],
    criteria: EvaluationCriteria | None = None,
) -> tuple[str, str, str]:
    if not rep_results:
        return "WATCH", "No representative scenario results.", "Run representative validation."

    c = criteria or EvaluationCriteria()
    avg_sharpe = sum(r.metrics.sharpe_ratio for r in rep_results) / len(rep_results)
    avg_pf = sum(r.metrics.profit_factor for r in rep_results) / len(rep_results)
    avg_wr = sum(r.metrics.win_rate_pct for r in rep_results) / len(rep_results)
    worst_exc_mdd = min((r.metrics.max_drawdown_pct for r in exc_results), default=0.0)

    if worst_exc_mdd <= c.retire_mdd_pct or (avg_sharpe < c.retire_sharpe and avg_pf < c.retire_min_pf):
        return (
            "RETIRE",
            f"Severe tail risk (worst exceptional MDD={worst_exc_mdd:.2f}%) or persistently negative Sharpe ({avg_sharpe:.2f}).",
            "Retire strategy from M03_Strategy active pool.",
        )
    if avg_sharpe < c.watch_min_sharpe or avg_pf < c.improve_min_pf:
        return (
            "IMPROVE",
            f"Sub-threshold risk-adjusted return (rep Sharpe={avg_sharpe:.2f}, PF={avg_pf:.2f}).",
            "Run Walk-Forward IS/OOS parameter optimization.",
        )
    if avg_sharpe >= c.active_min_sharpe and avg_wr >= c.active_min_win_rate_pct and worst_exc_mdd > c.active_worst_exc_mdd_pct:
        return (
            "ACTIVE",
            f"Strong risk-adjusted performance (rep Sharpe={avg_sharpe:.2f}, win_rate={avg_wr:.1f}%).",
            "Keep active; monitor on 14-day rolling trial cadence.",
        )
    return (
        "WATCH",
        f"Moderate performance (rep Sharpe={avg_sharpe:.2f}); regime-dependent.",
        "Restrict allocation in unfavorable regimes and re-evaluate next trial.",
    )


def evaluate_strategy(
    spec: StrategySpec,
    scenarios: list[ScenarioSpec],
    exec_config: ExecutionConfig | None = None,
    criteria: EvaluationCriteria | None = None,
) -> StrategyEvaluation:
    """Run paper trading across all scenarios for a strategy and produce evaluation."""
    env = PaperTradingEnvironment(exec_config)
    signal_fn = build_signal_function(spec.strategy_id)
    results: list[BacktestResult] = []
    for sc in scenarios:
        res = env.run_backtest(spec.strategy_id, sc, signal_fn, params=spec.default_params)
        results.append(res)

    rep_results = [r for r in results if r.scenario_category == "REPRESENTATIVE"]
    exc_results = [r for r in results if r.scenario_category == "EXCEPTIONAL"]

    verdict, rationale, action = _classify_verdict(rep_results, exc_results, criteria=criteria)
    rep_avg_sharpe = sum(r.metrics.sharpe_ratio for r in rep_results) / max(1, len(rep_results))
    rep_avg_ret = sum(r.metrics.total_return_pct for r in rep_results) / max(1, len(rep_results))
    rep_avg_wr = sum(r.metrics.win_rate_pct for r in rep_results) / max(1, len(rep_results))
    worst_exc_mdd = min((r.metrics.max_drawdown_pct for r in exc_results), default=0.0)

    favorable = sorted({r.regime for r in results if r.metrics.sharpe_ratio >= 0.4})
    unfavorable = sorted({r.regime for r in results if r.metrics.sharpe_ratio < 0.0})

    summary_rows = [
        {
            "scenario_id": r.scenario_id,
            "category": r.scenario_category,
            "regime": r.regime,
            "net_return_pct": r.metrics.total_return_pct,
            "gross_return_pct": r.metrics.gross_return_pct,
            "cost_drag_pct": r.metrics.cost_drag_pct,
            "sharpe": r.metrics.sharpe_ratio,
            "sortino": r.metrics.sortino_ratio,
            "mdd_pct": r.metrics.max_drawdown_pct,
            "win_rate_pct": r.metrics.win_rate_pct,
            "profit_factor": r.metrics.profit_factor,
            "trades": r.metrics.trade_count,
            "circuit_breaker": r.circuit_breaker_triggered,
        }
        for r in results
    ]

    return StrategyEvaluation(
        strategy_id=spec.strategy_id,
        parent_group=spec.parent_group,
        title=spec.title,
        verdict=verdict,
        rationale=rationale,
        rep_avg_sharpe=round(rep_avg_sharpe, 3),
        rep_avg_return_pct=round(rep_avg_ret, 2),
        rep_avg_win_rate_pct=round(rep_avg_wr, 2),
        exc_worst_mdd_pct=round(worst_exc_mdd, 2),
        favorable_regimes=favorable,
        unfavorable_regimes=unfavorable,
        scenario_results=summary_rows,
        recommended_action=action,
    )


def improve_strategy_walk_forward(
    spec: StrategySpec,
    scenario: ScenarioSpec,
    exec_config: ExecutionConfig | None = None,
) -> dict[str, Any]:
    """Perform 70/30 In-Sample / Out-of-Sample parameter tuning with overfitting guard."""
    bars = scenario.bars
    split_idx = max(30, int(len(bars) * 0.7))
    if len(bars) - split_idx < 20:
        return {"improved": False, "reason": "Insufficient bars for 70/30 walk-forward split."}

    is_spec = ScenarioSpec(
        scenario_id=f"{scenario.scenario_id}_IS",
        name=scenario.name,
        category=scenario.category,
        regime=scenario.regime,
        description="In-Sample 70%",
        ticker=scenario.ticker,
        data_source=scenario.data_source,
        bars=bars[:split_idx],
    )
    oos_spec = ScenarioSpec(
        scenario_id=f"{scenario.scenario_id}_OOS",
        name=scenario.name,
        category=scenario.category,
        regime=scenario.regime,
        description="Out-of-Sample 30%",
        ticker=scenario.ticker,
        data_source=scenario.data_source,
        bars=bars[split_idx:],
    )

    env = PaperTradingEnvironment(exec_config)
    signal_fn = build_signal_function(spec.strategy_id)

    baseline_oos = env.run_backtest(spec.strategy_id, oos_spec, signal_fn, params=spec.default_params)

    candidates: list[dict[str, float]] = []
    for bw in (0.15, 0.25, 0.35):
        for lb in (10.0, 20.0, 30.0):
            p = dict(spec.default_params)
            p["base_weight"] = bw
            p["lookback"] = lb
            if "fast" in p:
                p["fast"] = max(5.0, lb / 2.0)
                p["slow"] = lb * 1.5
            candidates.append(p)

    best_params = dict(spec.default_params)
    best_is_sharpe = -999.0
    for cand in candidates:
        res_is = env.run_backtest(spec.strategy_id, is_spec, signal_fn, params=cand)
        if res_is.metrics.sharpe_ratio > best_is_sharpe:
            best_is_sharpe = res_is.metrics.sharpe_ratio
            best_params = cand

    tuned_oos = env.run_backtest(spec.strategy_id, oos_spec, signal_fn, params=best_params)

    # Overfitting guard: OOS Sharpe must not degrade > 40% vs IS and must beat baseline OOS
    degradation = (
        ((best_is_sharpe - tuned_oos.metrics.sharpe_ratio) / abs(best_is_sharpe))
        if abs(best_is_sharpe) > 1e-6
        else 0.0
    )
    accepted = (
        tuned_oos.metrics.sharpe_ratio > baseline_oos.metrics.sharpe_ratio
        and tuned_oos.metrics.sharpe_ratio >= 0.30
        and degradation <= 0.40
    )

    return {
        "strategy_id": spec.strategy_id,
        "scenario_id": scenario.scenario_id,
        "baseline_oos_sharpe": baseline_oos.metrics.sharpe_ratio,
        "best_is_sharpe": round(best_is_sharpe, 3),
        "tuned_oos_sharpe": tuned_oos.metrics.sharpe_ratio,
        "best_params": best_params,
        "accepted": accepted,
        "reason": "OOS improvement verified without overfitting." if accepted else "Rejected by OOS overfitting guard.",
    }


def identify_new_strategy_candidates(evaluations: list[StrategyEvaluation]) -> list[dict[str, Any]]:
    """Identify regimes/scenarios where no existing M03 strategy achieves Sharpe >= 0.40."""
    by_scenario: dict[str, list[dict[str, Any]]] = {}
    for ev in evaluations:
        for row in ev.scenario_results:
            by_scenario.setdefault(row["scenario_id"], []).append(
                {"strategy_id": ev.strategy_id, "sharpe": row["sharpe"], "regime": row["regime"]}
            )

    candidates: list[dict[str, Any]] = []
    for sid, rows in by_scenario.items():
        best = max(rows, key=lambda x: x["sharpe"])
        if best["sharpe"] < 0.40:
            regime = best["regime"]
            proposal = (
                "Adaptive Vol-Breakout + Cash Buffer"
                if regime in ("CRISIS", "HIGH_VOL")
                else "Dual-Band Mean-Reversion + Dynamic Stop"
            )
            candidates.append(
                {
                    "gap_scenario_id": sid,
                    "regime": regime,
                    "best_existing_strategy": best["strategy_id"],
                    "best_existing_sharpe": best["sharpe"],
                    "proposed_new_strategy": proposal,
                    "status": "NEW_CANDIDATE",
                }
            )
    return candidates


def evaluate_all_strategies(
    scenarios: list[ScenarioSpec],
    strategies: list[StrategySpec] | None = None,
    exec_config: ExecutionConfig | None = None,
    criteria: EvaluationCriteria | None = None,
) -> dict[str, Any]:
    """Evaluate all M03 strategies and identify new strategy candidates."""
    specs = strategies or load_m03_strategies()
    evals = [evaluate_strategy(s, scenarios, exec_config=exec_config, criteria=criteria) for s in specs]
    new_candidates = identify_new_strategy_candidates(evals)

    verdict_counts: dict[str, int] = {"ACTIVE": 0, "WATCH": 0, "IMPROVE": 0, "RETIRE": 0}
    for ev in evals:
        verdict_counts[ev.verdict] = verdict_counts.get(ev.verdict, 0) + 1

    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "strategy_count": len(evals),
        "scenario_count": len(scenarios),
        "verdict_summary": verdict_counts,
        "evaluations": [asdict(ev) for ev in evals],
        "new_strategy_candidates": new_candidates,
    }


def render_evaluation_markdown(report: dict[str, Any]) -> str:
    """Render a structured Markdown Strategy Evaluation Report (전략 평가서)."""
    lines = [
        f"# M04 전략 모의투자 평가서 (Strategy Evaluation Report)",
        f"- 생성 일시: `{report['generated_at']}`",
        f"- 검증 전략 수: `{report['strategy_count']}` | 검증 시나리오 수: `{report['scenario_count']}`",
        f"- 판정 요약: {report['verdict_summary']}",
        "",
        "## 1. 전략별 종합 판정",
        "",
        "| 전략 ID | 판정 | 대표 평균 Sharpe | 대표 평균 수익률(%) | 대표 승률(%) | 예외 최악 MDD(%) | 유리 국면 | 불리 국면 |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for ev in report["evaluations"]:
        fav = ", ".join(ev["favorable_regimes"]) or "-"
        unfav = ", ".join(ev["unfavorable_regimes"]) or "-"
        lines.append(
            f"| `{ev['strategy_id']}` | **{ev['verdict']}** | {ev['rep_avg_sharpe']:.3f} | "
            f"{ev['rep_avg_return_pct']:.2f}% | {ev['rep_avg_win_rate_pct']:.1f}% | "
            f"{ev['exc_worst_mdd_pct']:.2f}% | {fav} | {unfav} |"
        )

    if report["new_strategy_candidates"]:
        lines.extend(["", "## 2. 신규 전략 식별 후보 (Coverage Gaps)", ""])
        for c in report["new_strategy_candidates"]:
            lines.append(
                f"- **{c['gap_scenario_id']}** (`{c['regime']}`): 기존 최고 `{c['best_existing_strategy']}` "
                f"(Sharpe={c['best_existing_sharpe']:.3f}) → 제안: **{c['proposed_new_strategy']}**"
            )

    lines.extend(["", "## 3. 전략별 권고 조치", ""])
    for ev in report["evaluations"]:
        lines.append(f"- `{ev['strategy_id']}` (**{ev['verdict']}**): {ev['rationale']} → {ev['recommended_action']}")

    return "\n".join(lines)


def save_evaluation_reports(report: dict[str, Any], out_dir: Path | None = None) -> tuple[Path, Path]:
    """Save evaluation report as both Markdown and JSON."""
    target_dir = out_dir or REPORTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.date.today().isoformat()
    md_path = target_dir / f"strategy_evaluation_{stamp}.md"
    json_path = target_dir / f"strategy_evaluation_{stamp}.json"
    md_path.write_text(render_evaluation_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return md_path, json_path
