"""Comprehensive unit & integration tests for M04_PaperTrading."""

from __future__ import annotations

import datetime as dt
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m04_core import (
    EvaluationCriteria,
    ExecutionConfig,
    LoopBreakpoints,
    PaperTradingEnvironment,
    analyze_market_regime,
    audit_prior_iteration,
    build_all_scenarios,
    calculate_trial_cadence,
    compute_m03_fingerprint,
    detect_m03_changes,
    evaluate_all_strategies,
    generate_calibrated_bars,
    identify_and_register_new_scenario,
    improve_strategy_walk_forward,
    load_discovered_scenarios,
    load_m03_strategies,
    record_trial_run,
    render_evaluation_markdown,
    run_recursive_lifecycle,
)
from m04_core.models import MarketBar, ScenarioSpec


class TestPaperTradingEnv(unittest.TestCase):
    def test_no_lookahead_t_plus_1_execution(self) -> None:
        bars = generate_calibrated_bars(start_price=10_000.0, num_days=40, annual_drift=0.25, annual_vol=0.10, seed=7)
        sc = ScenarioSpec(
            scenario_id="TEST_T1",
            name="Test T+1",
            category="REPRESENTATIVE",
            regime="BULL",
            description="Test",
            ticker="TEST",
            data_source="test",
            bars=bars,
        )
        env = PaperTradingEnvironment(ExecutionConfig(initial_cash=10_000_000.0))
        res = env.run_backtest("TEST_STRAT", sc, lambda hist, p: 0.30 if len(hist) >= 15 else 0.0)
        self.assertGreater(res.metrics.trade_count, 0)
        first_fill = env.fills[0]
        # Signal generated at index 14 (15th bar), must fill at index 15 (16th bar)
        self.assertEqual(first_fill.date, bars[15].date)
        self.assertGreater(res.metrics.cost_drag_pct, 0.0)

    def test_liquidity_cap_and_mdd_circuit_breaker(self) -> None:
        bars = generate_calibrated_bars(
            start_price=50_000.0,
            num_days=45,
            annual_drift=-0.85,
            annual_vol=0.35,
            seed=99,
            base_adtv=400_000_000.0,  # 5% ADTV = 20M < 35M target -> triggers partial cap
        )
        sc = ScenarioSpec(
            scenario_id="TEST_LIQ_MDD",
            name="Liquidity & MDD",
            category="EXCEPTIONAL",
            regime="CRISIS",
            description="Test",
            ticker="TEST",
            data_source="test",
            bars=bars,
        )
        env = PaperTradingEnvironment(ExecutionConfig(initial_cash=100_000_000.0, max_adtv_pct=0.05, mdd_limit_pct=-0.05))
        res = env.run_backtest("TEST_STRAT", sc, lambda hist, p: 0.35)
        self.assertGreater(res.metrics.rejected_or_partial_orders, 0)
        self.assertTrue(res.circuit_breaker_triggered)


class TestScenariosAndRegimeDetector(unittest.TestCase):
    def test_representative_and_exceptional_scenarios(self) -> None:
        scenarios = build_all_scenarios(ticker="KRX:005930", source="fallback", include_discovered=False)
        rep = [s for s in scenarios if s.category == "REPRESENTATIVE"]
        exc = [s for s in scenarios if s.category == "EXCEPTIONAL"]
        self.assertEqual(len(rep), 6)
        self.assertEqual(len(exc), 4)
        for s in scenarios:
            self.assertGreaterEqual(len(s.bars), 90)

    def test_anomaly_detection_and_new_scenario_registration(self) -> None:
        bars = generate_calibrated_bars(start_price=70_000.0, num_days=70, annual_drift=0.05, annual_vol=0.12, seed=11)
        # Inject a sharp -12% single-day tail shock on the last bar
        last = bars[-1]
        shock_close = round(bars[-2].close * 0.88, 2)
        bars[-1] = replace(last, close=shock_close, low=shock_close)

        snap = analyze_market_regime(bars, ticker="KRX:005930", data_source="test")
        self.assertIn("TAIL_RETURN_SHOCK", snap.anomalies)
        self.assertIn("DRAWDOWN_ACCELERATION", snap.anomalies)

    def test_trial_cadence_calculation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_file = Path(td) / "trial_state.json"
            sched_init = calculate_trial_cadence(today=dt.date(2026, 12, 23), state_path=state_file)
            self.assertTrue(sched_init.trial_due)
            self.assertEqual(sched_init.rolling_trial_days, 14)
            self.assertEqual(sched_init.walk_forward_days, 90)

            record_trial_run(as_of_date="2026-12-20", state_path=state_file)
            sched_recent = calculate_trial_cadence(today=dt.date(2026, 12, 23), state_path=state_file)
            self.assertFalse(sched_recent.trial_due)
            self.assertEqual(sched_recent.next_trial_due_date, "2027-01-03")

            sched_event = calculate_trial_cadence(
                m03_changed=True, regime_anomaly_detected=False, today=dt.date(2026, 12, 23), state_path=state_file
            )
            self.assertTrue(sched_event.should_run_now)


class TestM03IntegrationAndLifecycle(unittest.TestCase):
    def test_m03_fingerprint_and_strategy_loading(self) -> None:
        fp = compute_m03_fingerprint()
        self.assertTrue(len(fp) > 16)
        strategies = load_m03_strategies()
        self.assertGreaterEqual(len(strategies), 10)

        with tempfile.TemporaryDirectory() as td:
            cache_p = Path(td) / "m03_state.json"
            changed1, h1, prev1 = detect_m03_changes(update_cache=True, cache_path=cache_p)
            self.assertTrue(changed1)
            self.assertIsNone(prev1)
            changed2, h2, prev2 = detect_m03_changes(update_cache=False, cache_path=cache_p)
            self.assertFalse(changed2)
            self.assertEqual(h1, h2)
            self.assertEqual(prev2, h1)

    def test_full_evaluation_and_walk_forward_improvement(self) -> None:
        scenarios = build_all_scenarios(ticker="KRX:005930", source="fallback", include_discovered=False)
        strategies = load_m03_strategies()[:5]
        report = evaluate_all_strategies(scenarios, strategies=strategies)
        self.assertEqual(report["strategy_count"], 5)
        self.assertEqual(report["scenario_count"], 10)
        md = render_evaluation_markdown(report)
        self.assertIn("M04 전략 모의투자 평가서", md)

        wf = improve_strategy_walk_forward(strategies[0], scenarios[0])
        self.assertIn("baseline_oos_sharpe", wf)
        self.assertIn("tuned_oos_sharpe", wf)
        self.assertIn("accepted", wf)

    def test_save_and_load_discovered_scenario(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            disc_path = Path(td) / "discovered.json"
            snap, spec, saved = identify_and_register_new_scenario(
                ticker="KRX:005930", source="fallback", discovered_path=disc_path
            )
            self.assertIsNotNone(snap.regime)
            if spec is not None:
                self.assertTrue(saved)
                loaded = load_discovered_scenarios(disc_path)
                self.assertEqual(len(loaded), 1)


class TestRecursiveLifecycle(unittest.TestCase):
    def test_iteration_uses_different_data_same_scenario_types(self) -> None:
        s1 = build_all_scenarios(ticker="KRX:005930", source="fallback", include_discovered=False, iteration=1)
        s2 = build_all_scenarios(ticker="KRX:005930", source="fallback", include_discovered=False, iteration=2)
        self.assertEqual([x.scenario_id for x in s1], [x.scenario_id for x in s2])
        self.assertEqual([x.category for x in s1], [x.category for x in s2])
        # Actual bar closes must differ between iteration 1 and iteration 2
        self.assertNotEqual([b.close for b in s1[0].bars], [b.close for b in s2[0].bars])

    def test_recursive_loop_lessons_learned_and_breakpoints(self) -> None:
        res = run_recursive_lifecycle(
            ticker="KRX:005930",
            source="fallback",
            breakpoints=LoopBreakpoints(max_iterations=4, convergence_patience=2, max_seconds=20.0),
            save_outputs=False,
        )
        self.assertGreaterEqual(res["iterations_completed"], 2)
        self.assertLessEqual(res["iterations_completed"], 4)
        self.assertIn(res["stop_reason"], ("MAX_ITERATIONS_REACHED", "CONVERGENCE_REACHED"))
        # Iteration 2+ must have an audit of iteration 1
        self.assertIn("active_justified", res["iterations"][1]["audit_prior_iteration"])
        self.assertTrue(len(res["iterations"][1]["lessons_learned"]) >= 1)

    def test_time_budget_breakpoint_prevents_infinite_loop(self) -> None:
        res = run_recursive_lifecycle(
            ticker="KRX:005930",
            source="fallback",
            breakpoints=LoopBreakpoints(max_iterations=100, max_seconds=0.0),
            save_outputs=False,
        )
        self.assertEqual(res["iterations_completed"], 0)
        self.assertEqual(res["stop_reason"], "TIME_BUDGET_EXCEEDED")

    def test_data_origin_enforced_on_bars_and_guards(self) -> None:
        from m04_core.m01_data_provider import fetch_m01_market_series
        from m04_core.models import DataOriginError, MarketBar, assert_execution_eligible_origin

        syn_bars = generate_calibrated_bars(num_days=10, seed=1)
        self.assertTrue(all(b.data_origin == "SYNTHETIC" for b in syn_bars))

        fb_bars, fb_origin = fetch_m01_market_series(ticker="KRX:005930", source="fallback", min_bars=30)
        self.assertEqual(fb_origin, "FALLBACK")
        self.assertTrue(all(b.data_origin == "FALLBACK" for b in fb_bars))

        with self.assertRaises(DataOriginError):
            MarketBar(date="2026-12-30", open=1, high=1, low=1, close=1, volume=1, adtv=1, data_origin="UNKNOWN")
        with self.assertRaises(DataOriginError):
            assert_execution_eligible_origin("SYNTHETIC", context="test")
        with self.assertRaises(DataOriginError):
            assert_execution_eligible_origin("FALLBACK", context="test")
        self.assertEqual(assert_execution_eligible_origin("LIVE"), "LIVE")
        self.assertEqual(assert_execution_eligible_origin("CACHE"), "CACHE")


if __name__ == "__main__":
    unittest.main()
