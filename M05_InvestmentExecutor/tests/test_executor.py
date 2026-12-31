"""Unit and integration tests for M05_InvestmentExecutor."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m05_core import config as m05_config
from m05_core import capital_allocator, brokerage_client, monthly_evaluator
from m05_core.tax_and_fee import (
    calculate_monthly_tax_summary,
    calculate_trade_cost,
    estimate_earned_income_tax_base,
    korean_progressive_marginal_rate,
)


class TestKoreanTaxAndFees(unittest.TestCase):
    def test_100m_earned_income_tax_base_and_marginal_rate(self) -> None:
        base = estimate_earned_income_tax_base(100_000_000)
        # 100M - 14.75M - 8.25M = 77M -> 26.4% bracket
        self.assertAlmostEqual(base, 77_000_000.0, delta=1.0)
        self.assertAlmostEqual(korean_progressive_marginal_rate(base), 0.264, places=4)

    def test_trade_costs_kr_stock_and_etf(self) -> None:
        sell_kospi = calculate_trade_cost("SELL", "KOSPI", 10_000_000)
        self.assertAlmostEqual(sell_kospi.brokerage_fee_krw, 1_500.0)
        self.assertAlmostEqual(sell_kospi.transaction_tax_krw, 20_000.0)  # 0.20%

        sell_etf = calculate_trade_cost("SELL", "KR_ETF_EQUITY", 10_000_000)
        self.assertAlmostEqual(sell_etf.transaction_tax_krw, 0.0)

    def test_us_capital_gains_deduction_and_comprehensive_fin_income(self) -> None:
        res = calculate_monthly_tax_summary(
            us_realized_pnl_krw=5_000_000,
            ytd_us_realized_pnl_before_krw=0,
            dividend_income_krw=5_000_000,
            ytd_financial_income_before_krw=20_000_000,  # already at 20M threshold
            earned_income_krw=100_000_000,
        )
        # US: (5M - 2.5M) * 22% = 550,000
        self.assertAlmostEqual(res["us_capital_gains_tax_krw"], 550_000.0)
        # Fin income: 5M * 15.4% = 770,000 + surtax (26.4% - 15.4% = 11% * 5M = 550,000)
        self.assertAlmostEqual(res["financial_withholding_tax_krw"], 770_000.0)
        self.assertAlmostEqual(res["comprehensive_financial_surtax_krw"], 550_000.0)


class TestEndToEndExecutorWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self._orig_state = m05_config.STATE_DIR
        self._orig_reports = m05_config.REPORTS_DIR

        for mod in (m05_config, capital_allocator, brokerage_client, monthly_evaluator):
            mod.STATE_DIR = self.tmp_path / "state"
            mod.REPORTS_DIR = self.tmp_path / "reports"

    def tearDown(self) -> None:
        for mod in (m05_config, capital_allocator, brokerage_client, monthly_evaluator):
            mod.STATE_DIR = self._orig_state
            mod.REPORTS_DIR = self._orig_reports
        self._tmp.cleanup()

    def test_m01_env_check_detects_kis_and_missing_account(self) -> None:
        mock_env = self.tmp_path / ".env"
        mock_env.write_text("KIS_APP_KEY=dummy\nKIS_APP_SECRET=dummy\n", encoding="utf-8")
        status = m05_config.check_brokerage_env(env_path=mock_env)
        self.assertEqual(status["primary_broker"], "KIS")
        self.assertTrue(status["brokers"]["KIS"]["app_credentials_set"])
        self.assertIn("KIS_ACCOUNT_NO", status["missing_for_live_kis"])

    def test_deposit_allocate_execute_evaluate_priority_and_m03_directives(self) -> None:
        req = capital_allocator.estimate_required_capital(regime_override="BULL")
        self.assertGreater(req["total_required_krw"], 0)
        self.assertEqual(req["status"], "AWAITING_USER_DEPOSIT_FEEDBACK")

        ledger = capital_allocator.confirm_deposit(confirmed=True, actual_amount_krw=20_000_000, note="Test")
        self.assertEqual(ledger["total_confirmed_krw"], 20_000_000.0)

        plan = capital_allocator.allocate_capital(regime_override="BULL")
        self.assertGreater(len(plan["allocations"]), 0)
        self.assertGreaterEqual(plan["cash_reserve_pct"], 15.0)

        exec_res = brokerage_client.execute_trades(live=False, dry_run=True)
        self.assertEqual(exec_res["mode"], "DRY_RUN")
        self.assertGreater(exec_res["executed_count"], 0)
        currencies = {o["currency"] for o in exec_res["orders"]}
        self.assertIn("USD", currencies)

        # Evaluate month with explicit performance data (one WIN, one deep LOSS)
        perf_file = self.tmp_path / "perf.json"
        first_sid = plan["allocations"][0]["strategy_id"]
        second_sid = plan["allocations"][1]["strategy_id"] if len(plan["allocations"]) > 1 else "SM02_S2M01"
        perf_file.write_text(
            json.dumps(
                {
                    "month": "2026-12",
                    "earned_income_krw": 100_000_000,
                    "benchmark_return_pct": 0.5,
                    "portfolio_mdd_pct": -1.5,
                    "strategies": [
                        {
                            "strategy_id": first_sid,
                            "regime": "BULL",
                            "beginning_capital_krw": 5_000_000,
                            "kr_equity_realized_pnl_krw": 300_000,
                            "turnover_notional_krw": 5_000_000,
                            "market": "KOSPI",
                            "win_rate_pct": 70.0,
                        },
                        {
                            "strategy_id": second_sid,
                            "regime": "BULL",
                            "beginning_capital_krw": 5_000_000,
                            "kr_equity_realized_pnl_krw": -450_000,
                            "turnover_notional_krw": 5_000_000,
                            "market": "KOSPI",
                            "win_rate_pct": 20.0,
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        eval_res = monthly_evaluator.evaluate_month(month="2026-12", input_path=perf_file)
        self.assertEqual(len(eval_res["strategy_evaluations"]), 2)
        self.assertEqual(eval_res["strategy_evaluations"][0]["verdict"], "WIN")
        self.assertEqual(eval_res["strategy_evaluations"][1]["m03_action"], "RETIRE")

        # Verify M05 live override now takes priority over M04 in subsequent allocation
        plan2 = capital_allocator.allocate_capital(regime_override="BULL")
        alloc_ids = [a["strategy_id"] for a in plan2["allocations"]]
        self.assertNotIn(second_sid, alloc_ids)  # Retired by M05 live override!

        directives_path = self.tmp_path / "reports" / "m03_strategy_directives_2026-12.json"
        self.assertTrue(directives_path.exists())
        directives_data = json.loads(directives_path.read_text(encoding="utf-8"))
        self.assertEqual(directives_data["governance_rule"], "ALL_STRATEGY_CHANGES_ONLY_IN_M03_STRATEGY")
        self.assertEqual(directives_data["priority_rule"], "M05_LIVE > M04_PAPER")

    def test_kis_error_logging_msg_cd_and_msg1(self) -> None:
        from io import BytesIO
        from unittest.mock import patch

        client = brokerage_client.KISOrderClient(paper=False)
        fake_body = json.dumps({"rt_cd": "1", "msg_cd": "APBK0656", "msg1": "장운영일자가 아닙니다."}).encode("utf-8")

        class _FakeResp(BytesIO):
            def __enter__(self) -> "_FakeResp":
                return self
            def __exit__(self, *args: object) -> None:
                pass

        with patch("urllib.request.urlopen", return_value=_FakeResp(fake_body)):
            with self.assertLogs("m05_core.brokerage_client", level="ERROR") as cm:
                res = client._post_json("https://example.com/order", {"test": 1})
        self.assertEqual(res["msg_cd"], "APBK0656")
        self.assertIn("APBK0656", cm.output[0])
        self.assertIn("장운영일자가 아닙니다.", cm.output[0])

    def test_dynamic_exit_levels_reference_m02_m03_m04(self) -> None:
        from m05_core.exit_level_resolver import resolve_dynamic_exit_levels

        # SM01 stock with M02 +24% upside -> 75% capture = +18% TP
        sm01 = resolve_dynamic_exit_levels(
            symbol="NVDA",
            entry_price=140.0,
            market="US_STOCK",
            strategy_id="SM01_S2M01_Value_Quality_Long",
            regime="SIDEWAYS",
            m02_upside_override_pct=24.0,
        )
        # SM05 covered-call ETF -> capped upside & tighter stop
        sm05 = resolve_dynamic_exit_levels(
            symbol="441680",
            entry_price=9640.0,
            market="KR_ETF_OVERSEAS",
            qty=41,
            strategy_id="SM05_S2M01_Covered_Call_Income",
            regime="SIDEWAYS",
        )
        self.assertGreater(sm01["take_profit_pct"], sm05["take_profit_pct"])
        self.assertEqual(sm01["reference_sources"]["m03_strategy_group"], "SM01")
        self.assertEqual(sm05["reference_sources"]["m03_strategy_group"], "SM05")
        self.assertIsNotNone(sm01["reference_sources"]["m04_verdict"])
        self.assertEqual(sm05["averaging_down"], "FORBIDDEN")
        self.assertEqual(sm05["partial_exit_plan"]["tp1_qty"] + sm05["partial_exit_plan"]["tp2_qty"], 41)
        self.assertEqual(sm05["partial_exit_plan"]["partial_sl_qty"] + sm05["partial_exit_plan"]["final_sl_qty"], 41)

    def test_sync_exit_orders_daily_close_ratchet(self) -> None:
        capital_allocator.confirm_deposit(confirmed=True, actual_amount_krw=5_000_000, note="Ratchet test")
        capital_allocator.allocate_capital(regime_override="SIDEWAYS")
        brokerage_client.execute_trades(live=False, dry_run=True)

        # Simulate daily close rally on 360750 -> stops ratchet up
        res1 = brokerage_client.sync_exit_orders(live=False, dry_run=True, latest_prices={"360750": 22000.0})
        pos1 = next(p for p in res1["positions"] if p["symbol"] == "360750")
        self.assertTrue(pos1["partial_exit_plan"]["ratchet_moved"])
        high_sl1 = pos1["partial_exit_plan"]["partial_sl_price"]

        # Simulate pullback to 20000 -> stops must not drop
        res2 = brokerage_client.sync_exit_orders(live=False, dry_run=True, latest_prices={"360750": 20000.0})
        pos2 = next(p for p in res2["positions"] if p["symbol"] == "360750")
        self.assertFalse(pos2["partial_exit_plan"]["ratchet_moved"])
        self.assertEqual(pos2["partial_exit_plan"]["partial_sl_price"], high_sl1)

    def test_r1_blocks_synthetic_and_fallback_data_origin(self) -> None:
        capital_allocator.confirm_deposit(confirmed=True, actual_amount_krw=5_000_000, note="Guard test")
        with self.assertRaises(m05_config.DataOriginGuardError):
            capital_allocator.allocate_capital(regime_override="SIDEWAYS", data_origin="FALLBACK")
        capital_allocator.allocate_capital(regime_override="SIDEWAYS", data_origin="LIVE")
        with self.assertRaises(m05_config.DataOriginGuardError):
            brokerage_client.execute_trades(live=False, dry_run=True, data_origin="SYNTHETIC")
        with self.assertRaises(m05_config.DataOriginGuardError):
            brokerage_client.execute_trades(live=False, dry_run=True, data_origin="FALLBACK")
        with self.assertRaises(m05_config.DataOriginGuardError):
            brokerage_client.sync_exit_orders(live=False, dry_run=True, data_origin="SYNTHETIC")

    def test_r3_kill_switch_idempotency_and_reconciliation_guards(self) -> None:
        ks = m05_config.get_kill_switch_state()
        self.assertFalse(ks["live_enabled_by_default"])

        capital_allocator.confirm_deposit(confirmed=True, actual_amount_krw=5_000_000, note="R3 test")
        capital_allocator.allocate_capital(regime_override="SIDEWAYS")

        # 1. Idempotency: second dry-run call on same day skips duplicate orders
        first = brokerage_client.execute_trades(live=False, dry_run=True)
        self.assertGreater(first["executed_count"], 0)
        second = brokerage_client.execute_trades(live=False, dry_run=True)
        self.assertEqual(second["executed_count"], 0)
        self.assertEqual(second["skipped_idempotent_count"], first["executed_count"])

        # 2. Kill-switch / M06 block blocks live execution
        (m05_config.STATE_DIR / "kill_switch.json").write_text(
            json.dumps({"active": True, "reason": "manual_emergency"}), encoding="utf-8"
        )
        with self.assertRaises(m05_config.KillSwitchActiveError):
            brokerage_client.execute_trades(live=True, dry_run=False)
        (m05_config.STATE_DIR / "kill_switch.json").unlink()

        (m05_config.STATE_DIR / "m06_block_signal.json").write_text(
            json.dumps({"blocked": True, "reason": "M06_failure"}), encoding="utf-8"
        )
        with self.assertRaises(m05_config.KillSwitchActiveError):
            brokerage_client.sync_exit_orders(live=True, dry_run=False)
        (m05_config.STATE_DIR / "m06_block_signal.json").unlink()

        # 3. Reconciliation mismatch in exit_orders.json blocks execution
        exits_path = m05_config.STATE_DIR / "exit_orders.json"
        exits_data = json.loads(exits_path.read_text(encoding="utf-8"))
        first_sym = next(iter(exits_data["positions"]))
        exits_data["positions"][first_sym]["split_tp_orders"] = [
            {"leg": "TP1", "qty": 99999, "price": 100.0, "status": "DRY_RUN"}
        ]
        exits_path.write_text(json.dumps(exits_data, ensure_ascii=False, indent=2), encoding="utf-8")
        with self.assertRaises(m05_config.ReconciliationError):
            brokerage_client.execute_trades(live=False, dry_run=True)

    def test_market_hours_defer_and_no_reserve_orders(self) -> None:
        from unittest.mock import MagicMock, patch

        capital_allocator.confirm_deposit(confirmed=True, actual_amount_krw=5_000_000, note="Market hours test")
        capital_allocator.allocate_capital(regime_override="SIDEWAYS")

        mock_client = MagicMock()
        mock_client.is_ready.return_value = True
        mock_client.fetch_domestic_holdings.return_value = []
        mock_client.fetch_overseas_holdings.return_value = []
        mock_client.fetch_overseas_current_price.return_value = 140.5
        mock_client.place_overseas_cash_order.return_value = {"rt_cd": "0", "msg_cd": "APBK0013", "msg1": "OK"}
        mock_client.place_domestic_cash_order.return_value = {"rt_cd": "0", "msg_cd": "APBK0013", "msg1": "OK"}

        with patch.object(brokerage_client, "KISOrderClient", return_value=mock_client), \
             patch.object(brokerage_client, "check_brokerage_env", return_value={"brokers": {"KIS": {"ready_for_live": True}}, "missing_for_live_kis": []}):
            # 1. Outside regular market hours: defer all live orders, never call reserve APIs
            with patch.object(brokerage_client, "_is_market_regular_open", return_value=False):
                closed_res = brokerage_client.execute_trades(live=True, dry_run=False)
                self.assertEqual(closed_res["executed_count"], 0)
                self.assertGreater(closed_res["deferred_market_closed_count"], 0)
                mock_client.place_overseas_cash_order.assert_not_called()
                mock_client.place_overseas_reserve_order.assert_not_called()
                mock_client.place_domestic_cash_order.assert_not_called()
                mock_client.place_domestic_reserve_sell.assert_not_called()

            # 2. Inside regular market hours: execute live orders with live overseas price
            with patch.object(brokerage_client, "_is_market_regular_open", return_value=True):
                open_res = brokerage_client.execute_trades(live=True, dry_run=False)
                self.assertGreater(open_res["executed_count"], 0)
                self.assertEqual(open_res["deferred_market_closed_count"], 0)
                nvda_orders = [o for o in open_res["orders"] if o["symbol"] == "NVDA"]
                self.assertEqual(len(nvda_orders), 1)
                self.assertEqual(nvda_orders[0]["price_local"], 140.5)
                mock_client.place_overseas_reserve_order.assert_not_called()
                mock_client.place_domestic_reserve_sell.assert_not_called()

            # 3. sync_exit_orders outside KRX market hours defers without calling reserve sell API
            with patch.object(brokerage_client, "_is_market_regular_open", return_value=False):
                sync_res = brokerage_client.sync_exit_orders(live=True, dry_run=False, refresh=True)
                kr_positions = [p for p in sync_res["positions"] if not p["market"].startswith("US")]
                self.assertGreater(len(kr_positions), 0)
                self.assertTrue(all(p["take_profit_order_status"] == "AWAITING_MARKET_OPEN" for p in kr_positions))
                mock_client.place_domestic_reserve_sell.assert_not_called()

    def test_reconcile_blocks_exit_price_inversion_and_dryrun_preserves_live(self) -> None:
        # 1. Price inversion (stop_loss >= take_profit) must raise ReconciliationError
        inverted = {
            "360750": {
                "qty": 23,
                "stop_loss_price": 23110.0,
                "take_profit_price": 21090.0,
                "split_tp_orders": [],
            }
        }
        with self.assertRaises(m05_config.ReconciliationError):
            brokerage_client.reconcile_exit_state(inverted)

        # 2. DRY_RUN sync_exit_orders must preserve live-rebased entry_price & status
        capital_allocator.confirm_deposit(confirmed=True, actual_amount_krw=5_000_000, note="Preserve live test")
        capital_allocator.allocate_capital(regime_override="SIDEWAYS")
        brokerage_client.execute_trades(live=False, dry_run=True)

        exits_path = m05_config.STATE_DIR / "exit_orders.json"
        exits_data = json.loads(exits_path.read_text(encoding="utf-8"))
        exits_data["positions"]["360750"]["entry_price"] = 24545.0
        exits_data["positions"]["360750"]["stop_loss_price"] = 23110.0
        exits_data["positions"]["360750"]["take_profit_price"] = 27245.0
        exits_data["positions"]["360750"]["partial_exit_plan"]["tp1_price"] = 25895.0
        exits_data["positions"]["360750"]["partial_exit_plan"]["tp2_price"] = 27245.0
        exits_data["positions"]["360750"]["partial_exit_plan"]["final_sl_price"] = 23110.0
        exits_data["positions"]["360750"]["take_profit_order_status"] = "AWAITING_MARKET_OPEN"
        exits_path.write_text(json.dumps(exits_data, ensure_ascii=False, indent=2), encoding="utf-8")

        res = brokerage_client.sync_exit_orders(live=False, dry_run=True)
        pos = next(p for p in res["positions"] if p["symbol"] == "360750")
        self.assertEqual(pos["entry_price"], 24545.0)
        self.assertEqual(pos["take_profit_order_status"], "AWAITING_MARKET_OPEN")
        self.assertGreater(pos["take_profit_price"], pos["stop_loss_price"])


if __name__ == "__main__":
    unittest.main()
