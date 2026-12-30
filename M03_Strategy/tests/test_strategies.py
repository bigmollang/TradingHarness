"""Unit tests for M03_Strategy core utilities and all 6 skill scripts."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = WORKSPACE_ROOT / ".agents" / "skills"
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import (
    RiskConfig,
    bollinger_pct_b,
    build_sm01_input,
    build_sm02_input,
    build_sm03_input,
    build_sm04_input,
    build_sm05_input,
    build_sm06_input,
    check_mdd_circuit_breaker,
    compute_net_return,
    evaluate_trade_plan,
    max_drawdown,
    realized_volatility,
    rsi,
    sma,
    write_strategy_report,
)


def _load(rel_path: str):
    path = SKILLS_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestCoreRulesAndIndicators(unittest.TestCase):
    def test_mdd_circuit_breaker(self) -> None:
        self.assertEqual(check_mdd_circuit_breaker(-0.02, -0.15)["status"], "NORMAL")
        self.assertEqual(check_mdd_circuit_breaker(-0.11, -0.15)["status"], "WARNING")
        self.assertEqual(check_mdd_circuit_breaker(-0.16, -0.15)["status"], "BREACHED")

    def test_net_return_deducts_costs(self) -> None:
        res = compute_net_return(10.0, fee_bps=1.5, tax_bps=18.0, slippage_bps=10.0, round_trip=True)
        self.assertAlmostEqual(res["total_cost_pct"], 0.41, places=4)
        self.assertAlmostEqual(res["net_return_pct"], 9.59, places=4)

    def test_write_strategy_report_creates_markdown(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            path = write_strategy_report(
                "SM01_Test",
                {"S2M01": {"candidates": [{"ticker": "005930.KS", "passed": True}]}},
                reports_dir=tmpdir,
                source="demo",
            )
            self.assertTrue(path.exists())
            content = path.read_text(encoding="utf-8")
            self.assertIn("# SM01_Test Execution Report", content)
            self.assertIn("005930.KS", content)

    def test_evaluate_trade_plan_approves_good_trade(self) -> None:
        cfg = RiskConfig(nav=100_000_000, max_risk_pct=0.01)
        res = evaluate_trade_plan("005930.KS", entry_price=70_000, target_price=84_000, stop_price=65_000, adtv=500_000_000_000, config=cfg)
        self.assertTrue(res["approved"])
        self.assertGreater(res["sizing"]["shares"], 0)
        self.assertGreaterEqual(res["risk_reward_ratio"], 2.5)

    def test_indicators(self) -> None:
        prices = [100.0 + i for i in range(25)]
        self.assertAlmostEqual(sma(prices, 5), 122.0)
        self.assertEqual(rsi(prices, 14), 100.0)
        self.assertIsNotNone(bollinger_pct_b(prices, 20))
        self.assertIsNotNone(realized_volatility(prices, 20))
        self.assertAlmostEqual(max_drawdown([100.0, 120.0, 90.0, 110.0]), -0.25)


class TestSkillRunners(unittest.TestCase):
    def test_universal_runner(self) -> None:
        mod = _load("m03-universal-rules/scripts/check_trade_rules.py")
        out = mod.run(mod.DEFAULT_DEMO)
        self.assertEqual(len(out["evaluations"]), 2)
        self.assertTrue(out["evaluations"][0]["approved"])
        self.assertFalse(out["evaluations"][1]["approved"])

    def test_sm01_runner(self) -> None:
        mod = _load("sm01-directional-equity/scripts/run_sm01.py")
        out = mod.run(mod.DEFAULT_DEMO)
        self.assertIn("S2M01", out)
        self.assertIn("S2M02", out)
        self.assertIn("S2M03", out)
        self.assertTrue(out["S2M01"]["candidates"][0]["passed"])
        self.assertTrue(out["S2M03"]["candidates"][0]["passed"])

    def test_sm02_runner(self) -> None:
        mod = _load("sm02-global-macro-etf/scripts/run_sm02.py")
        out = mod.run(mod.DEFAULT_DEMO)
        self.assertEqual(out["S2M01"]["regime"], "STAGFLATION")
        self.assertEqual(out["S2M03"]["recommended_hedge_ratio_pct"], 75.0)

    def test_sm03_runner(self) -> None:
        mod = _load("sm03-event-driven/scripts/run_sm03.py")
        out = mod.run(mod.DEFAULT_DEMO)
        self.assertTrue(out["S2M01"]["candidates"][0]["passed"])
        self.assertFalse(out["S2M01"]["candidates"][1]["passed"])
        self.assertTrue(out["S2M02"]["candidates"][0]["passed"])
        self.assertFalse(out["S2M02"]["candidates"][1]["passed"])
        self.assertTrue(out["S2M03"]["candidates"][0]["passed"])
        self.assertTrue(out["S2M04"]["candidates"][0]["passed"])

    def test_sm04_runner(self) -> None:
        mod = _load("sm04-systematic-quant/scripts/run_sm04.py")
        out = mod.run(mod.DEFAULT_DEMO)
        self.assertEqual(out["S2M01"]["ranked_assets"][0]["signal"], "ENTER_LONG")
        self.assertEqual(sum(1 for r in out["S2M02"]["rankings"] if r["selected"]), 2)
        self.assertEqual(out["S2M03"]["signals"][0]["signal"], "STAGED_BUY")

    def test_build_sm06_input_with_mocked_m02(self) -> None:
        fake_rnd = {
            "tech_keyword": "NPU",
            "peer_comparison": [
                {"entity": "SK하이닉스", "project_and_paper_count": 10, "funding_krw_m": 0.0, "peer_share_pct": 66.7},
                {"entity": "삼성전자", "project_and_paper_count": 5, "funding_krw_m": 0.0, "peer_share_pct": 33.3},
            ],
        }
        fake_paper = {"beneficiaries": [{"ticker": "HON", "paper_alignment_score": 0.85, "is_essential_bottleneck": True, "roadmap_underappreciated": True}]}
        with patch("SM06_Innovation_Causal_Analysis.sm06_innovation_causal.analyze_rnd_funding_dominance", return_value=fake_rnd), patch(
            "SM06_Innovation_Causal_Analysis.sm06_innovation_causal.analyze_frontier_paper_beneficiaries", return_value=fake_paper
        ):
            data = build_sm06_input(tech_keyword="NPU", peer_entities=["SK하이닉스", "삼성전자"])
            self.assertEqual(data["s2m01_rnd_dominance"]["peer_comparison"][0]["entity"], "SK하이닉스")
            self.assertEqual(data["s2m02_paper_beneficiaries"][0]["ticker"], "HON")

    def test_sm06_runner(self) -> None:
        mod = _load("sm06-research-innovation-alpha/scripts/run_sm06.py")
        out = mod.run(mod.DEFAULT_DEMO)
        self.assertEqual(out["S2M01"]["leader"], "SK하이닉스")
        self.assertEqual(out["S2M01"]["dominance_signal"], "STRONG_LEAD")
        self.assertTrue(out["S2M02"]["beneficiaries"][0]["passed"])

    def test_sm05_runner(self) -> None:
        mod = _load("sm05-volatility-income/scripts/run_sm05.py")
        out = mod.run(mod.DEFAULT_DEMO)
        s2m02 = out["S2M02"]
        self.assertAlmostEqual(s2m02["risk_asset_weight_pct"] + s2m02["cash_weight_pct"], 100.0, places=1)


class TestM01M02Provider(unittest.TestCase):
    def setUp(self) -> None:
        from m03_core.m01_m02_provider import _ensure_paths

        _ensure_paths()

    def test_provider_paths_exist(self) -> None:
        from m03_core.m01_m02_provider import M01_ROOT, M02_ROOT

        self.assertTrue(M01_ROOT.exists(), f"Missing {M01_ROOT}")
        self.assertTrue(M02_ROOT.exists(), f"Missing {M02_ROOT}")

    def test_m01_m02_contract_audit(self) -> None:
        from check_m01_m02_contract import audit_contracts

        res = audit_contracts()
        self.assertEqual(res["status"], "PASS", f"Contract gaps detected: {res}")

    def test_build_sm02_input_with_mocked_macro(self) -> None:
        fake_snap = {
            "as_of": "2026-12-23",
            "usd_krw_series": [1350.0 + i * 2.0 for i in range(20)],
            "usd_krw_latest": 1388.0,
            "dxy": 106.2,
            "us_10y_pct": 4.2,
            "us_3m_pct": 4.0,
            "kr_base_rate_pct": 3.0,
            "fred": {"T10Y2Y": [0.2], "DFII10": [1.9], "CPIAUCSL": [315.0] + [310.0] * 13, "INDPRO": [101.0] + [103.0] * 12},
        }
        with patch("SM05_Macro_Analysis.sm05_macro.fetch_macro_snapshot", return_value=fake_snap), patch(
            "SM06_Innovation_Causal_Analysis.sm06_innovation_causal.fetch_google_news_rss", return_value=[]
        ):
            data = build_sm02_input(fx_days=30)
            self.assertEqual(data["s2m01_macro"]["growth_trend"], "DOWN")
            self.assertEqual(data["s2m01_macro"]["inflation_trend"], "UP")
            self.assertEqual(data["s2m01_macro"]["real_rate_pct"], 1.9)
            self.assertEqual(data["s2m03_fx"]["usd_krw"], 1388.0)
            self.assertEqual(data["s2m03_fx"]["dxy"], 106.2)

    def test_build_sm03_input_with_mocked_sm04(self) -> None:
        fake_ev = {
            "ticker": "KRX:005930",
            "spinoff_detected": True,
            "buyback_trust_or_cancel_filed": True,
            "debt_to_equity_pct": 35.0,
            "operating_margin_pct": 14.0,
            "dividend_yield_pct": 2.5,
            "fcf_to_dividend_ratio": 1.9,
            "adtv": 500_000_000_000.0,
        }
        fake_trade = {"latest_asp_mom_pct": 6.5}
        fake_backlog = {"contract_signal_count": 2}
        with patch("SM04_Leading_Alternative_Analysis.sm04_leading.analyze_event_driven_signals", return_value=fake_ev), patch(
            "SM04_Leading_Alternative_Analysis.sm04_leading.analyze_trade_asp", return_value=fake_trade
        ), patch("SM04_Leading_Alternative_Analysis.sm04_leading.analyze_backlog_contracts", return_value=fake_backlog):
            data = build_sm03_input(corp_codes=["00126380"], ticker="KRX:005930")
            self.assertEqual(len(data["s2m01_spinoffs"]), 1)
            self.assertTrue(data["s2m02_buybacks"][0]["trust_contract_or_cancel_filed"])
            self.assertEqual(data["s2m03_pre_earnings"][0]["asp_yoy_pct"], 6.5)
            self.assertEqual(len(data["s2m04_index_events"]), 1)

    def test_build_sm05_input_with_mocked_m01(self) -> None:
        fake_tv = [
            {"ticker": "AMEX:JEPI", "dividends_yield_current": 7.8, "Perf.Y": 12.0},
            {"ticker": "AMEX:SPY", "Perf.Y": 20.0},
        ]
        fake_bars = [{"close": 500.0 + (i % 5)} for i in range(30)]
        with patch("scrapers.global_market_scraper.fetch_tradingview_fundamentals", return_value=fake_tv), patch(
            "scrapers.global_market_scraper.fetch_yahoo_chart", return_value=fake_bars
        ):
            data = build_sm05_input(income_etfs=["AMEX:JEPI"], target_symbol="SPY")
            self.assertEqual(data["s2m01_income_etfs"][0]["benchmark_return_1y_pct"], 20.0)
            self.assertEqual(len(data["s2m02_vol_targeting"]["prices"]), 30)

    def test_build_sm04_input_with_mocked_m01(self) -> None:
        fake_bars = [{"close": 100.0 + i * 0.5} for i in range(210)]
        fake_tv = [
            {
                "ticker": "NASDAQ:NVDA",
                "price_earnings_ttm": 30.0,
                "price_book_fq": 10.0,
                "return_on_equity": 40.0,
                "gross_margin": 72.0,
                "debt_to_equity": 0.2,
                "Perf.6M": 25.0,
                "Volatility.M": 22.0,
            }
        ]
        with patch("scrapers.global_market_scraper.fetch_yahoo_chart", return_value=fake_bars), patch(
            "scrapers.global_market_scraper.fetch_tradingview_fundamentals", return_value=fake_tv
        ):
            data = build_sm04_input(symbols=["SPY"], universe_tickers=["NASDAQ:NVDA"])
            self.assertEqual(len(data["s2m01_assets"]["SPY"]), 210)
            self.assertEqual(data["s2m02_universe"][0]["ticker"], "NASDAQ:NVDA")

    def test_mid_small_cap_discovery_in_sm01_and_sm04(self) -> None:
        fake_rows = [
            {
                "ticker": "KOSDAQ:058470",
                "description": "LEENO Industrial",
                "sector": "Electronic Technology",
                "market_cap_basic": 2_500_000_000_000.0,
                "adtv": 15_000_000_000.0,
                "close": 160_000.0,
                "price_earnings_ttm": 18.0,
                "price_book_fq": 3.5,
                "enterprise_value_ebitda_ttm": 11.0,
                "return_on_equity": 22.0,
                "return_on_invested_capital": 24.0,
                "gross_margin": 48.0,
                "debt_to_equity": 0.15,
                "earnings_per_share_diluted_yoy_growth_ttm": 18.0,
                "total_revenue_yoy_growth_ttm": 16.0,
                "Perf.6M": 14.0,
                "Volatility.M": 21.0,
            }
        ]
        with patch("SM02_Quantitative_Analysis.sm02_quant.scan_mid_small_caps", return_value=fake_rows), patch(
            "scrapers.mid_small_cap_screener.scan_mid_small_caps", return_value=fake_rows
        ), patch("scrapers.global_market_scraper.fetch_yahoo_chart", return_value=[]):
            sm01_data = build_sm01_input(tickers=None, cap_tier="mid-small", market="korea")
            self.assertEqual(sm01_data["s2m01_universe"][0]["ticker"], "KOSDAQ:058470")
            self.assertEqual(sm01_data["cap_tier"], "mid-small")

            sm04_data = build_sm04_input(symbols=["SPY"], universe_tickers=None, cap_tier="mid-small", market="korea")
            self.assertEqual(sm04_data["s2m02_universe"][0]["ticker"], "KOSDAQ:058470")
            self.assertEqual(sm04_data["cap_tier"], "mid-small")

    def test_trend_and_sm03_sm06_weighting_outranks_static_only(self) -> None:
        from SM02_Quantitative_Analysis.sm02_quant import screen_mid_small_cap_candidates
        from run_strategy import STRATEGY_WEIGHTS

        self.assertEqual(STRATEGY_WEIGHTS["sm03"], 0.25)
        self.assertEqual(STRATEGY_WEIGHTS["sm06"], 0.25)
        self.assertGreater(STRATEGY_WEIGHTS["sm03"] + STRATEGY_WEIGHTS["sm06"], STRATEGY_WEIGHTS["sm01"] + STRATEGY_WEIGHTS["sm02"])

        fake_rows = [
            {
                "ticker": "STATIC_ONLY_DECEL",
                "close": 10000.0,
                "SMA50": 10500.0,
                "SMA200": 11000.0,
                "Perf.1M": -8.0,
                "Perf.3M": -12.0,
                "Perf.6M": -15.0,
                "price_earnings_ttm": 8.0,
                "enterprise_value_ebitda_ttm": 5.0,
                "return_on_equity": 16.0,
                "return_on_invested_capital": 15.0,
                "gross_margin": 35.0,
                "earnings_per_share_diluted_yoy_growth_ttm": 25.0,
                "earnings_per_share_diluted_yoy_growth_fq": 5.0,
                "total_revenue_yoy_growth_ttm": 20.0,
                "total_revenue_yoy_growth_fq": 5.0,
            },
            {
                "ticker": "TREND_INFLECTION_ALPHA",
                "close": 12000.0,
                "SMA50": 11000.0,
                "SMA200": 10000.0,
                "Perf.1M": 9.0,
                "Perf.3M": 18.0,
                "Perf.6M": 25.0,
                "price_earnings_ttm": 16.0,
                "enterprise_value_ebitda_ttm": 9.0,
                "return_on_equity": 14.0,
                "return_on_invested_capital": 14.0,
                "gross_margin": 35.0,
                "earnings_per_share_diluted_yoy_growth_ttm": 10.0,
                "earnings_per_share_diluted_yoy_growth_fq": 35.0,
                "total_revenue_yoy_growth_ttm": 8.0,
                "total_revenue_yoy_growth_fq": 22.0,
            },
        ]
        with patch("SM02_Quantitative_Analysis.sm02_quant.scan_mid_small_caps", return_value=fake_rows):
            res = screen_mid_small_cap_candidates(
                sm03_signals={"TREND_INFLECTION_ALPHA": 85.0, "STATIC_ONLY_DECEL": 30.0},
                sm06_signals={"TREND_INFLECTION_ALPHA": 88.0, "STATIC_ONLY_DECEL": 30.0},
            )
            self.assertEqual(res["candidates"][0]["ticker"], "TREND_INFLECTION_ALPHA")
            self.assertGreater(res["candidates"][0]["stat_trend_score"], res["candidates"][1]["stat_trend_score"])
            self.assertGreater(res["candidates"][0]["price_trend_score"], res["candidates"][1]["price_trend_score"])

    def test_build_sm01_input_with_mocked_m01_m02(self) -> None:
        fake_tv = [{"ticker": "KRX:005930", "close": 70000.0, "beta_1_year": 1.1}]
        fake_quant = {
            "name": "Samsung Electronics",
            "S2M02_relative_valuation": {"trailing_per": 11.0, "forward_per": 10.0, "pbr": 1.1, "ev_ebitda": 5.2},
            "S2M03_absolute_valuation": {"S3M01_dcf": {"fair_value_per_share": 90000.0}},
            "S2M04_capital_efficiency": {"roe_pct": 14.0, "roic_pct": 13.0, "wacc_pct": 8.5},
        }
        fake_qual = {"S2M02": {"moat_rating": "Narrow"}}
        fake_cons = {"implied_eps_momentum_pct": 8.5, "target_upside_pct": 15.0}
        with patch("scrapers.global_market_scraper.fetch_tradingview_fundamentals", return_value=fake_tv), patch(
            "SM02_Quantitative_Analysis.sm02_quant.run_analysis", return_value=fake_quant
        ), patch("SM03_Qualitative_Analysis.sm03_qual.run_qualitative_analysis", return_value=fake_qual), patch(
            "SM04_Leading_Alternative_Analysis.sm04_leading.analyze_consensus_revision", return_value=fake_cons
        ):
            data = build_sm01_input(tickers=["KRX:005930"])
            row = data["s2m01_universe"][0]
            self.assertEqual(row["ticker"], "KRX:005930")
            self.assertEqual(row["intrinsic_value"], 90000.0)
            self.assertEqual(row["moat"], "Narrow")
            self.assertEqual(data["s2m03_universe"][0]["eps_rev_1m_pct"], 8.5)

    def test_market_hours_reservation_and_pre_open_reevaluation(self) -> None:
        from datetime import datetime, timedelta, timezone
        from m03_core.universal_rules import (
            plan_reserved_order_with_reevaluation,
            reevaluate_before_execution,
        )

        # 14:45 KST: US market is closed -> RESERVE with pre-open re-evaluation required
        kst_afternoon = datetime(2026, 12, 30, 14, 45, tzinfo=timezone(timedelta(hours=9)))
        resv = plan_reserved_order_with_reevaluation(
            ticker="NVDA",
            market="US",
            side="BUY",
            qty=2,
            reference_price=135.0,
            target_price=165.0,
            stop_price=125.0,
            now=kst_afternoon,
        )
        self.assertEqual(resv["execution_mode"], "RESERVE")
        self.assertTrue(resv["requires_pre_execution_reevaluation"])

        # Valid thesis & small drift -> FINAL_EXECUTE
        ok_eval = reevaluate_before_execution(
            resv,
            latest_price=136.0,
            latest_target_price=165.0,
            latest_stop_price=125.0,
            thesis_still_valid=True,
        )
        self.assertEqual(ok_eval["decision"], "FINAL_EXECUTE")
        self.assertTrue(ok_eval["approved"])

        # Invalidated thesis or large drift -> CANCEL_RESERVATION
        bad_eval = reevaluate_before_execution(
            resv,
            latest_price=150.0,
            latest_target_price=165.0,
            latest_stop_price=125.0,
            thesis_still_valid=False,
        )
        self.assertEqual(bad_eval["decision"], "CANCEL_RESERVATION")
        self.assertFalse(bad_eval["approved"])

    def test_partial_exit_plan_splits_tp_and_sl(self) -> None:
        from m03_core.universal_rules import compute_partial_exit_plan

        plan = compute_partial_exit_plan(
            entry_price=24545.0,
            qty=23,
            stop_loss_price=23110.0,
            take_profit_price=27245.0,
        )
        self.assertEqual(plan["tp1_qty"] + plan["tp2_qty"], 23)
        self.assertEqual(plan["tp1_qty"], 11)
        self.assertEqual(plan["partial_sl_qty"] + plan["final_sl_qty"], 23)
        self.assertEqual(plan["partial_sl_qty"], 9)
        self.assertGreater(plan["tp2_price"], plan["tp1_price"])
        self.assertGreater(plan["partial_sl_price"], plan["final_sl_price"])

        single = compute_partial_exit_plan(
            entry_price=100.0, qty=1, stop_loss_price=92.0, take_profit_price=112.0
        )
        self.assertEqual(single["tp1_qty"], 0)
        self.assertEqual(single["tp2_qty"], 1)

    def test_daily_close_ratchet_never_lowers_stops(self) -> None:
        from m03_core.universal_rules import compute_partial_exit_plan, update_daily_close_exit_levels

        plan = compute_partial_exit_plan(
            entry_price=24545.0, qty=23, stop_loss_price=23110.0, take_profit_price=27245.0
        )
        # Close rises to 26000 -> stops should ratchet up
        up = update_daily_close_exit_levels(plan, latest_close=26000.0, stop_loss_pct=5.85)
        self.assertTrue(up["ratchet_moved"])
        self.assertGreater(up["partial_sl_price"], plan["partial_sl_price"])
        self.assertGreater(up["final_sl_price"], plan["final_sl_price"])

        # Close drops to 25000 -> stops must NOT move down
        down = update_daily_close_exit_levels(up, latest_close=25000.0, stop_loss_pct=5.85)
        self.assertFalse(down["ratchet_moved"])
        self.assertEqual(down["partial_sl_price"], up["partial_sl_price"])
        self.assertEqual(down["final_sl_price"], up["final_sl_price"])

    def test_r2_cross_module_contract_pass_and_mismatch_fail(self) -> None:
        from check_m01_m02_contract import audit_contracts, audit_cross_module_contracts
        from m04_core.models import ExecutionConfig

        full = audit_contracts()
        self.assertEqual(full["status"], "PASS")
        self.assertEqual(full["cross_module_contract"]["status"], "PASS")

        # Mismatch fixture 1: missing SM06 in level_1
        bad_sm06 = audit_cross_module_contracts(
            overrides={
                "strategy_methods": {
                    "naming_convention": {"level_1": "SM01, SM02, SM03, SM04, SM05"},
                    "strategies": [{"id": f"SM0{i}"} for i in range(1, 7)],
                }
            }
        )
        self.assertEqual(bad_sm06["status"], "ACTION_REQUIRED")
        self.assertTrue(any("SM06" in g or "level_1" in g for g in bad_sm06["gaps"]))

        # Mismatch fixture 2: unit error (% vs ratio for mdd_limit_pct)
        bad_unit = audit_cross_module_contracts(
            overrides={"m04_exec_config": ExecutionConfig(mdd_limit_pct=15.0)}
        )
        self.assertEqual(bad_unit["status"], "ACTION_REQUIRED")
        self.assertTrue(any("mdd_limit_pct" in g for g in bad_unit["gaps"]))


if __name__ == "__main__":
    unittest.main()
