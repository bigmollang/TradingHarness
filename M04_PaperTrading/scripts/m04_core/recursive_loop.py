"""Recursive evaluation, lessons-learned criteria refinement, and breakpoint governance."""

from __future__ import annotations

import datetime as dt
import json
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .lifecycle_manager import (
    EvaluationCriteria,
    evaluate_all_strategies,
    improve_strategy_walk_forward,
)
from .models import ExecutionConfig, ScenarioSpec
from .scenario_engine import build_all_scenarios
from .strategy_adapter import StrategySpec, load_m03_strategies

M04_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = M04_ROOT / "reports"
HISTORY_PATH = REPORTS_DIR / "recursive_history.json"


@dataclass(frozen=True)
class LoopBreakpoints:
    """Safety breakpoints preventing infinite recursion."""

    max_iterations: int = 5
    convergence_patience: int = 2
    min_active_strategies: int = 1
    max_seconds: float = 30.0


def _clamp(val: float, low: float, high: float) -> float:
    return round(max(low, min(high, val)), 3)


def _classify_favorable_by_regime(evaluations: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group strategies that perform best in each market regime."""
    by_regime: dict[str, list[dict[str, Any]]] = {}
    for ev in evaluations:
        sid = ev["strategy_id"]
        for row in ev.get("scenario_results", []):
            reg = row["regime"]
            by_regime.setdefault(reg, []).append(
                {"strategy_id": sid, "sharpe": row["sharpe"], "net_return_pct": row["net_return_pct"]}
            )
    ranked: dict[str, list[dict[str, Any]]] = {}
    for reg, items in by_regime.items():
        # Deduplicate by strategy_id keeping average Sharpe in that regime
        agg: dict[str, list[float]] = {}
        for it in items:
            agg.setdefault(it["strategy_id"], []).append(it["sharpe"])
        avg_list = [
            {"strategy_id": k, "avg_sharpe": round(sum(v) / len(v), 3)}
            for k, v in agg.items()
        ]
        avg_list.sort(key=lambda x: x["avg_sharpe"], reverse=True)
        ranked[reg] = avg_list[:3]
    return ranked


def audit_prior_iteration(
    prev_evals: list[dict[str, Any]],
    curr_evals: list[dict[str, Any]],
    criteria: EvaluationCriteria,
) -> tuple[dict[str, Any], EvaluationCriteria, list[str]]:
    """Evaluate justification of iteration k-1 verdicts on iteration k's fresh data."""
    prev_by_id = {e["strategy_id"]: e for e in prev_evals}
    curr_by_id = {e["strategy_id"]: e for e in curr_evals}

    active_total = 0
    active_justified = 0
    improve_total = 0
    improve_gained = 0
    watch_total = 0
    watch_recovered = 0

    for sid, prev_ev in prev_by_id.items():
        curr_ev = curr_by_id.get(sid)
        if curr_ev is None:
            continue
        verdict = prev_ev["verdict"]
        if verdict == "ACTIVE":
            active_total += 1
            if curr_ev["rep_avg_sharpe"] >= criteria.watch_min_sharpe:
                active_justified += 1
        elif verdict == "IMPROVE":
            improve_total += 1
            if curr_ev["rep_avg_sharpe"] > prev_ev["rep_avg_sharpe"]:
                improve_gained += 1
        elif verdict == "WATCH":
            watch_total += 1
            if curr_ev["rep_avg_sharpe"] >= criteria.active_min_sharpe:
                watch_recovered += 1

    lessons: list[str] = []
    new_c = criteria

    # Rule 1: If ACTIVE calls failed on fresh data (precision < 60%), tighten active_min_sharpe
    if active_total >= 2 and (active_justified / active_total) < 0.60:
        new_c = replace(new_c, active_min_sharpe=_clamp(new_c.active_min_sharpe + 0.05, 0.15, 0.80))
        lessons.append(
            f"ACTIVE precision low ({active_justified}/{active_total}); tightened active_min_sharpe -> {new_c.active_min_sharpe}."
        )

    # Rule 2: If >80% of strategies were flagged IMPROVE across multi-regime averages,
    # calibrate watch_min_sharpe & active_min_sharpe slightly downward within safe bounds
    improve_ratio = improve_total / max(1, len(prev_by_id))
    if improve_ratio > 0.80 and new_c.watch_min_sharpe > -0.05:
        new_c = replace(
            new_c,
            watch_min_sharpe=_clamp(new_c.watch_min_sharpe - 0.10, -0.10, 0.40),
            active_min_sharpe=_clamp(new_c.active_min_sharpe - 0.05, 0.20, 0.80),
        )
        lessons.append(
            f"Excessive IMPROVE rate ({improve_ratio:.0%}) across multi-regime stress; "
            f"calibrated watch_min_sharpe -> {new_c.watch_min_sharpe}, active_min_sharpe -> {new_c.active_min_sharpe}."
        )

    # Rule 3: If WATCH strategies frequently recovered, relax active_min_win_rate slightly
    if watch_total >= 2 and (watch_recovered / watch_total) >= 0.50:
        new_c = replace(new_c, active_min_win_rate_pct=_clamp(new_c.active_min_win_rate_pct - 2.0, 38.0, 55.0))
        lessons.append(
            f"WATCH strategies recovered ({watch_recovered}/{watch_total}); relaxed active_min_win_rate_pct -> {new_c.active_min_win_rate_pct}%."
        )

    if not lessons:
        lessons.append("Prior verdicts aligned with fresh out-of-sample data; evaluation criteria maintained.")

    audit_summary = {
        "active_justified": f"{active_justified}/{active_total}",
        "improve_gained": f"{improve_gained}/{improve_total}",
        "watch_recovered": f"{watch_recovered}/{watch_total}",
        "criteria_adjusted": new_c != criteria,
    }
    return audit_summary, new_c, lessons


def run_recursive_lifecycle(
    ticker: str = "KRX:005930",
    source: str = "auto",
    breakpoints: LoopBreakpoints | None = None,
    exec_config: ExecutionConfig | None = None,
    initial_criteria: EvaluationCriteria | None = None,
    save_outputs: bool = True,
) -> dict[str, Any]:
    """Recursively evaluate, classify, improve, discover, retire, and refine criteria."""
    bp = breakpoints or LoopBreakpoints()
    criteria = initial_criteria or EvaluationCriteria()
    active_pool: list[StrategySpec] = list(load_m03_strategies())
    retired_ids: list[str] = []
    discovered_candidate_ids: set[str] = set()

    iterations: list[dict[str, Any]] = []
    prev_evals: list[dict[str, Any]] | None = None
    prev_verdict_map: dict[str, str] | None = None
    stable_streak = 0
    stop_reason = "MAX_ITERATIONS_REACHED"
    t_start = time.perf_counter()

    for it in range(1, bp.max_iterations + 1):
        if (time.perf_counter() - t_start) >= bp.max_seconds:
            stop_reason = "TIME_BUDGET_EXCEEDED"
            break
        if len(active_pool) < bp.min_active_strategies:
            stop_reason = "NO_ACTIVE_STRATEGIES_LEFT"
            break

        # Build fresh data for this iteration while keeping scenario types identical
        scenarios: list[ScenarioSpec] = build_all_scenarios(
            ticker=ticker, source=source, include_discovered=True, iteration=it
        )
        report = evaluate_all_strategies(
            scenarios, strategies=active_pool, exec_config=exec_config, criteria=criteria
        )
        curr_evals = report["evaluations"]
        favorable_by_regime = _classify_favorable_by_regime(curr_evals)

        # Audit prior iteration's verdicts & refine evaluation criteria (Lessons Learned)
        if prev_evals is not None:
            audit_summary, next_criteria, lessons = audit_prior_iteration(prev_evals, curr_evals, criteria)
        else:
            audit_summary = {"note": "Baseline iteration (no prior iteration to audit)."}
            next_criteria = criteria
            lessons = ["Initial baseline evaluation completed."]

        # Apply lifecycle actions for next iteration: Improve, Retire, Identify New
        improved_ids: list[str] = []
        newly_retired: list[str] = []
        next_pool: list[StrategySpec] = []
        anchor_sc = next((s for s in scenarios if s.scenario_id == "REP_M01_ACTUAL_WINDOW"), scenarios[0])

        for spec in active_pool:
            ev = next(e for e in curr_evals if e["strategy_id"] == spec.strategy_id)
            if ev["verdict"] == "RETIRE":
                retired_ids.append(spec.strategy_id)
                newly_retired.append(spec.strategy_id)
                continue
            if ev["verdict"] == "IMPROVE":
                wf = improve_strategy_walk_forward(spec, anchor_sc, exec_config=exec_config)
                if wf.get("accepted"):
                    spec = replace(spec, default_params=wf["best_params"])
                    improved_ids.append(spec.strategy_id)
            next_pool.append(spec)

        # Instantiate newly identified strategy candidates into the pool (capped to avoid bloat)
        added_candidates: list[str] = []
        for cand in report["new_strategy_candidates"]:
            prop = cand["proposed_new_strategy"].replace(" ", "_").replace("+", "").replace("__", "_")
            cid = f"M04_NEW_{prop}"
            if cid not in discovered_candidate_ids and len(added_candidates) < 2:
                discovered_candidate_ids.add(cid)
                added_candidates.append(cid)
                next_pool.append(
                    StrategySpec(
                        strategy_id=cid,
                        parent_group="M04_DISCOVERED",
                        title=cand["proposed_new_strategy"],
                        default_params={"base_weight": 0.25, "lookback": 20.0},
                    )
                )

        curr_verdict_map = {e["strategy_id"]: e["verdict"] for e in curr_evals}
        criteria_unchanged = next_criteria == criteria
        verdicts_unchanged = prev_verdict_map is not None and curr_verdict_map == prev_verdict_map
        if criteria_unchanged and verdicts_unchanged and not added_candidates and not newly_retired:
            stable_streak += 1
        else:
            stable_streak = 0

        iterations.append(
            {
                "iteration": it,
                "active_pool_size": len(active_pool),
                "verdict_summary": report["verdict_summary"],
                "favorable_by_regime": favorable_by_regime,
                "improved_strategies": improved_ids,
                "retired_strategies": newly_retired,
                "added_new_candidates": added_candidates,
                "audit_prior_iteration": audit_summary,
                "lessons_learned": lessons,
                "criteria_used": asdict(criteria),
                "criteria_next": asdict(next_criteria),
                "scenario_data_sources": sorted({s.data_source for s in scenarios}),
            }
        )

        prev_evals = curr_evals
        prev_verdict_map = curr_verdict_map
        criteria = next_criteria
        active_pool = next_pool

        if stable_streak >= bp.convergence_patience:
            stop_reason = "CONVERGENCE_REACHED"
            break

    result = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "ticker": ticker,
        "iterations_completed": len(iterations),
        "stop_reason": stop_reason,
        "breakpoints": asdict(bp),
        "final_active_pool_size": len(active_pool),
        "total_retired": retired_ids,
        "final_criteria": asdict(criteria),
        "iterations": iterations,
    }

    if save_outputs:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        HISTORY_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        md_path = REPORTS_DIR / f"recursive_lessons_learned_{dt.date.today().isoformat()}.md"
        md_path.write_text(render_recursive_markdown(result), encoding="utf-8")
        result["saved_files"] = {"history_json": str(HISTORY_PATH), "lessons_md": str(md_path)}

    return result


def render_recursive_markdown(result: dict[str, Any]) -> str:
    """Render recursive lifecycle & lessons-learned report in Markdown."""
    lines = [
        "# M04 재귀적 모의투자 평가 및 레슨런 보고서",
        f"- 생성 일시: `{result['generated_at']}` | 종목: `{result['ticker']}`",
        f"- 완료 이터레이션: `{result['iterations_completed']}` | 종료 사유(Breakpoint): **`{result['stop_reason']}`**",
        f"- 최종 활성 전략 수: `{result['final_active_pool_size']}` | 퇴출 전략 수: `{len(result['total_retired'])}`",
        "",
    ]
    for it in result["iterations"]:
        lines.extend(
            [
                f"## Iteration {it['iteration']}",
                f"- 판정 요약: `{it['verdict_summary']}`",
                f"- 개선(Walk-Forward 채택): `{it['improved_strategies'] or '없음'}`",
                f"- 퇴출: `{it['retired_strategies'] or '없음'}` | 신규 후보 편입: `{it['added_new_candidates'] or '없음'}`",
                f"- 이전 이터레이션 감사: `{it['audit_prior_iteration']}`",
                f"- **레슨런(Lessons Learned)**:",
            ]
        )
        for lesson in it["lessons_learned"]:
            lines.append(f"  - {lesson}")
        lines.append("")
    return "\n".join(lines)
