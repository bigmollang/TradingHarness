"""Monthly after-tax return calculation, Win/Loss evaluation, Executor evolution, and M03 directives."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import DEFAULT_EARNED_INCOME_KRW, REPORTS_DIR, STATE_DIR, ensure_dirs
from .tax_and_fee import calculate_monthly_tax_summary, calculate_trade_cost


def _judge_portfolio(net_return_pct: float, benchmark_pct: float, mdd_pct: float) -> str:
    if net_return_pct > 0.0 and net_return_pct >= benchmark_pct and mdd_pct > -5.0:
        return "WIN"
    if net_return_pct >= 0.0 and mdd_pct > -5.0:
        return "NEUTRAL"
    return "LOSS"


def _judge_strategy(net_return_pct: float, win_rate_pct: float, consecutive_losses: int) -> str:
    if net_return_pct > 0.0 and win_rate_pct >= 50.0:
        return "WIN"
    if net_return_pct < -2.0 or consecutive_losses >= 2:
        return "LOSS"
    return "WATCH"


def _load_or_build_monthly_inputs(month: str, input_path: Path | None = None) -> dict[str, Any]:
    if input_path and input_path.exists():
        return json.loads(input_path.read_text(encoding="utf-8"))

    # Build from allocation_plan + trade_ledger if available
    plan_path = STATE_DIR / "allocation_plan.json"
    ledger_path = STATE_DIR / "trade_ledger.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {"trades": []}

    trades_for_month = [t for t in ledger.get("trades", []) if str(t.get("month", "")).startswith(month)]
    strategies: list[dict[str, Any]] = []
    by_sid: dict[str, list[dict[str, Any]]] = {}
    for t in trades_for_month:
        by_sid.setdefault(t["strategy_id"], []).append(t)

    for alloc in plan.get("allocations", []):
        sid = alloc["strategy_id"]
        sid_trades = by_sid.get(sid, [])
        fees = sum(float(t.get("brokerage_fee_krw", 0)) + float(t.get("fx_cost_krw", 0)) for t in sid_trades)
        tx_tax = sum(float(t.get("transaction_tax_krw", 0)) for t in sid_trades)
        capital = float(alloc.get("allocated_krw", 0))
        strategies.append(
            {
                "strategy_id": sid,
                "parent_group": alloc.get("parent_group", ""),
                "regime": plan.get("current_regime", "SIDEWAYS"),
                "beginning_capital_krw": capital,
                "kr_equity_realized_pnl_krw": 0.0,
                "kr_etf_overseas_realized_pnl_krw": 0.0,
                "us_realized_pnl_krw": 0.0,
                "unrealized_pnl_change_krw": 0.0,
                "dividend_income_krw": 0.0,
                "fees_krw": fees,
                "transaction_tax_krw": tx_tax,
                "win_rate_pct": 50.0 if sid_trades else 0.0,
                "mdd_pct": 0.0,
            }
        )

    return {
        "month": month,
        "earned_income_krw": DEFAULT_EARNED_INCOME_KRW,
        "benchmark_return_pct": 0.50,
        "portfolio_mdd_pct": 0.0,
        "strategies": strategies,
    }


def evaluate_month(
    month: str | None = None,
    input_path: Path | None = None,
) -> dict[str, Any]:
    """Run start-of-month after-tax return calculation, Win/Loss evaluation, and M03 directive generation."""
    ensure_dirs()
    target_month = month or datetime.now().strftime("%Y-%m")
    data = _load_or_build_monthly_inputs(target_month, input_path)
    earned_income = float(data.get("earned_income_krw", DEFAULT_EARNED_INCOME_KRW))
    benchmark_pct = float(data.get("benchmark_return_pct", 0.50))

    overrides_path = STATE_DIR / "live_strategy_overrides.json"
    prev_overrides = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.exists() else {}

    ytd_us_pnl = float(data.get("ytd_us_realized_pnl_before_krw", 0.0))
    ytd_fin_income = float(data.get("ytd_financial_income_before_krw", 0.0))

    strategy_evals: list[dict[str, Any]] = []
    tot_capital = 0.0
    tot_gross_pnl = 0.0
    tot_fees_and_tx = 0.0
    tot_income_tax = 0.0
    tot_net_pnl = 0.0

    directives: list[dict[str, Any]] = []

    for s in data.get("strategies", []):
        sid = s["strategy_id"]
        cap = float(s.get("beginning_capital_krw", 0.0))
        kr_pnl = float(s.get("kr_equity_realized_pnl_krw", 0.0))
        kr_etf_pnl = float(s.get("kr_etf_overseas_realized_pnl_krw", 0.0))
        us_pnl = float(s.get("us_realized_pnl_krw", 0.0))
        unrealized = float(s.get("unrealized_pnl_change_krw", 0.0))
        dividend = float(s.get("dividend_income_krw", 0.0))
        fees = float(s.get("fees_krw", 0.0))
        tx_tax = float(s.get("transaction_tax_krw", 0.0))

        # If fees/tx_tax omitted but notional_krw provided, estimate using Korean cost model
        if fees == 0.0 and tx_tax == 0.0 and float(s.get("turnover_notional_krw", 0.0)) > 0:
            est = calculate_trade_cost("SELL", s.get("market", "KOSPI"), float(s["turnover_notional_krw"]))
            fees = est.brokerage_fee_krw + est.fx_cost_krw
            tx_tax = est.transaction_tax_krw

        tax_res = calculate_monthly_tax_summary(
            kr_equity_realized_pnl_krw=kr_pnl,
            kr_etf_overseas_realized_pnl_krw=kr_etf_pnl,
            us_realized_pnl_krw=us_pnl,
            ytd_us_realized_pnl_before_krw=ytd_us_pnl,
            dividend_income_krw=dividend,
            ytd_financial_income_before_krw=ytd_fin_income,
            earned_income_krw=earned_income,
        )
        ytd_us_pnl += us_pnl
        ytd_fin_income += max(0.0, dividend) + max(0.0, kr_etf_pnl)

        gross_pnl = kr_pnl + kr_etf_pnl + us_pnl + unrealized + dividend
        income_tax = tax_res["total_income_tax_krw"]
        net_pnl = gross_pnl - fees - tx_tax - income_tax
        net_ret_pct = round((net_pnl / cap) * 100, 2) if cap > 0 else 0.0
        gross_ret_pct = round((gross_pnl / cap) * 100, 2) if cap > 0 else 0.0

        prev_losses = int(prev_overrides.get(sid, {}).get("consecutive_losses", 0))
        win_rate = float(s.get("win_rate_pct", 50.0))
        prelim = _judge_strategy(net_ret_pct, win_rate, prev_losses + (1 if net_ret_pct < 0 else 0))
        new_consecutive_losses = 0 if prelim == "WIN" else (prev_losses + 1 if net_ret_pct < 0 else prev_losses)

        # Determine M03 directive (all strategy actions happen ONLY in M03_Strategy)
        regime = str(s.get("regime", "SIDEWAYS")).upper()
        if new_consecutive_losses >= 3 or net_ret_pct <= -8.0:
            m03_action = "RETIRE"
            live_status = "RETIRE"
            lesson = f"실투자 연속 손실({new_consecutive_losses}회) 또는 임계 손실({net_ret_pct}%) 도달 → M03에서 퇴출 및 대체 전략 식별 필요."
        elif prelim == "LOSS":
            m03_action = "IMPROVE"
            live_status = "LOSS"
            lesson = f"{regime} 국면에서 세후 {net_ret_pct}% 부진 → M03에서 진입/손절 파라미터 개선 및 불리 국면 재분류 필요."
        elif prelim == "WIN":
            m03_action = "CLASSIFY_FAVORABLE"
            live_status = "WIN"
            lesson = f"{regime} 국면에서 세후 +{net_ret_pct}% 달성 → M03에서 유리 국면({regime}) 확정 및 비중 유지."
        else:
            m03_action = "WATCH"
            live_status = "WATCH"
            lesson = f"{regime} 국면에서 보합({net_ret_pct}%) → 비용/세금 드래그 점검 후 M03 모니터링 유지."

        prev_overrides[sid] = {
            "month": target_month,
            "status": live_status,
            "net_return_pct": net_ret_pct,
            "consecutive_losses": new_consecutive_losses,
            "priority": "M05_LIVE > M04_PAPER",
            "lesson": lesson,
        }
        directives.append(
            {
                "strategy_id": sid,
                "target_module": "M03_Strategy",
                "action": m03_action,
                "regime": regime,
                "evidence_net_return_pct": net_ret_pct,
                "reason": lesson,
            }
        )

        tot_capital += cap
        tot_gross_pnl += gross_pnl
        tot_fees_and_tx += fees + tx_tax
        tot_income_tax += income_tax
        tot_net_pnl += net_pnl

        strategy_evals.append(
            {
                "strategy_id": sid,
                "regime": regime,
                "capital_krw": round(cap, 2),
                "gross_pnl_krw": round(gross_pnl, 2),
                "fees_and_tx_tax_krw": round(fees + tx_tax, 2),
                "income_tax_krw": round(income_tax, 2),
                "net_pnl_krw": round(net_pnl, 2),
                "gross_return_pct": gross_ret_pct,
                "net_return_pct": net_ret_pct,
                "verdict": prelim,
                "m03_action": m03_action,
                "lesson_learned": lesson,
            }
        )

    # Check if uncovered regime / weak coverage warrants NEW_CANDIDATE directive in M03
    if strategy_evals and all(ev["verdict"] != "WIN" for ev in strategy_evals):
        directives.append(
            {
                "strategy_id": "NEW_REGIME_CANDIDATE",
                "target_module": "M03_Strategy",
                "action": "IDENTIFY_NEW",
                "regime": strategy_evals[0]["regime"],
                "evidence_net_return_pct": round((tot_net_pnl / tot_capital) * 100, 2) if tot_capital else 0.0,
                "reason": "전 전략이 해당 월 승(WIN) 달성에 실패함 → M03에서 현재 시장 국면 특화 신규 전략 식별 필요.",
            }
        )

    overrides_path.write_text(json.dumps(prev_overrides, ensure_ascii=False, indent=2), encoding="utf-8")

    portfolio_net_ret_pct = round((tot_net_pnl / tot_capital) * 100, 2) if tot_capital > 0 else 0.0
    portfolio_gross_ret_pct = round((tot_gross_pnl / tot_capital) * 100, 2) if tot_capital > 0 else 0.0
    portfolio_mdd_pct = float(data.get("portfolio_mdd_pct", 0.0))
    portfolio_verdict = _judge_portfolio(portfolio_net_ret_pct, benchmark_pct, portfolio_mdd_pct)

    # Executor self-evaluation & monthly lessons learned (always runs regardless of WIN/LOSS)
    cost_drag_pct = round(((tot_fees_and_tx + tot_income_tax) / tot_capital) * 100, 3) if tot_capital > 0 else 0.0
    executor_lesson = {
        "month": target_month,
        "portfolio_verdict": portfolio_verdict,
        "portfolio_net_return_pct": portfolio_net_ret_pct,
        "cost_and_tax_drag_pct": cost_drag_pct,
        "executor_kpis": {
            "tax_model": "KR_2026_100M_EARNED_INCOME",
            "rule_violations": 0,
            "cost_drag_pct": cost_drag_pct,
            "live_override_count": len(strategy_evals),
        },
        "executor_improvements": [
            f"[{portfolio_verdict}] 세금·수수료 드래그 {cost_drag_pct}% 점검: 국내주식형 ETF/ISA 절세 비중 및 해외주식 250만 원 공제 한도 관리 강화.",
            "M05 실투자 결과를 M04 모의평가보다 우선 반영하여 다음 달 자본 배분 가중치 자동 갱신.",
        ],
    }
    lessons_path = STATE_DIR / "executor_lessons.json"
    lessons_history = json.loads(lessons_path.read_text(encoding="utf-8")) if lessons_path.exists() else []
    lessons_history.append(executor_lesson)
    lessons_path.write_text(json.dumps(lessons_history, ensure_ascii=False, indent=2), encoding="utf-8")

    # Save M03-only directives
    directives_payload = {
        "month": target_month,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "governance_rule": "ALL_STRATEGY_CHANGES_ONLY_IN_M03_STRATEGY",
        "priority_rule": "M05_LIVE > M04_PAPER",
        "directives": directives,
    }
    (REPORTS_DIR / f"m03_strategy_directives_{target_month}.json").write_text(
        json.dumps(directives_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = {
        "month": target_month,
        "earned_income_baseline_krw": int(earned_income),
        "portfolio": {
            "total_capital_krw": round(tot_capital, 2),
            "gross_pnl_krw": round(tot_gross_pnl, 2),
            "fees_and_transaction_tax_krw": round(tot_fees_and_tx, 2),
            "income_tax_krw": round(tot_income_tax, 2),
            "net_pnl_krw": round(tot_net_pnl, 2),
            "gross_return_pct": portfolio_gross_ret_pct,
            "net_return_pct": portfolio_net_ret_pct,
            "benchmark_return_pct": benchmark_pct,
            "verdict": portfolio_verdict,
        },
        "executor_evaluation": executor_lesson,
        "strategy_evaluations": strategy_evals,
        "m03_directives_count": len(directives),
    }
    (REPORTS_DIR / f"monthly_evaluation_{target_month}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md_lines = [
        f"# 월간 실투자 성과 정산 및 평가 보고서 ({target_month})",
        "",
        f"- **전체 포트폴리오 판정**: **{portfolio_verdict}** (세후 순수익률 `{portfolio_net_ret_pct}%` vs 벤치마크 `{benchmark_pct}%`)",
        f"- **세법 기준**: 대한민국 2026년 세법 (사용자 근로소득 `{int(earned_income):,}`원 기준)",
        f"- **총 수수료·거래세**: {tot_fees_and_tx:,.0f} KRW | **소득/양도세 충당**: {tot_income_tax:,.0f} KRW",
        "",
        "## 전략별 세후 성과 및 M03 지시사항 (M05 실투자 > M04 모의투자 우선)",
        "| 전략 ID | 국면 | 세전 수익률 | 세후 수익률 | 판정 | M03 조치 |",
        "| :--- | :--- | ---: | ---: | :--- | :--- |",
    ]
    for ev in strategy_evals:
        md_lines.append(
            f"| {ev['strategy_id']} | {ev['regime']} | {ev['gross_return_pct']}% | {ev['net_return_pct']}% | {ev['verdict']} | {ev['m03_action']} |"
        )
    md_lines.extend(
        [
            "",
            "## Executor 월간 레슨런 (승/패 무관)",
            *[f"- {imp}" for imp in executor_lesson["executor_improvements"]],
            "",
            f"> 전략 분류·개선·신규식별·퇴출 지시는 `reports/m03_strategy_directives_{target_month}.json`에 기록되었으며, 실제 전략 변경은 `M03_Strategy`에서만 수행합니다.",
        ]
    )
    (REPORTS_DIR / f"monthly_evaluation_{target_month}.md").write_text("\n".join(md_lines), encoding="utf-8")
    return summary
