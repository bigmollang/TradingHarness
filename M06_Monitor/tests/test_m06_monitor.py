"""Unit tests for M06_Monitor core scripts."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import dynamic_scheduler
import lessons_memory
import monitor_cycle
import performance_evaluator
import upgrade_manager


class TestDynamicScheduler(unittest.TestCase):
    def test_weekly_strategy_clamped_to_one_business_day(self) -> None:
        # 2026-05-04 16:00 KST (Monday). 2026-05-05 is Children's Day (KRX holiday), US is open.
        now_kst = datetime.fromisoformat("2026-05-04T16:00:00+09:00")
        krx = dynamic_scheduler.compute_next_monitor(
            market="KRX", regime="normal", strategy_id="SM01", strategy_interval="1w", now=now_kst
        )
        self.assertTrue(krx["capped_by_max_1_business_day"])
        self.assertEqual(krx["interval_label"], "1 business day (max cap)")
        # Should skip 05-05 (KRX holiday) and land on 05-06
        self.assertTrue(krx["next_check_kst"].startswith("2026-05-06"))

        us = dynamic_scheduler.compute_next_monitor(
            market="US", regime="normal", strategy_id="SM01", strategy_interval="1w", now=now_kst
        )
        # US is open on 05-05; next US post-close (16:05 EDT on 05-04 or 05-05) is <= 05-06 KST
        self.assertTrue(us["capped_by_max_1_business_day"])
        self.assertIn("2026-05-05", us["next_check_kst"])

    def test_shorter_interval_wins(self) -> None:
        now_kst = datetime.fromisoformat("2026-12-30T10:00:00+09:00")
        # Event surge (15m) beats normal strategy (1d)
        res_surge = dynamic_scheduler.compute_next_monitor(
            market="KRX", regime="event_surge", strategy_id="SM01", now=now_kst
        )
        self.assertEqual(res_surge["interval_minutes"], 15)
        self.assertEqual(res_surge["chosen_driver"], "regime:event_surge")

        # Strategy 10m beats normal regime (1d)
        res_strat = dynamic_scheduler.compute_next_monitor(
            market="KRX", regime="normal", strategy_interval="10m", now=now_kst
        )
        self.assertEqual(res_strat["interval_minutes"], 10)
        self.assertEqual(res_strat["chosen_driver"], "strategy")

        # Reserve order pending elevates normal -> volatility_alert (60m)
        res_res = dynamic_scheduler.compute_next_monitor(
            market="KRX", regime="normal", reserve_order_pending=True, now=now_kst
        )
        self.assertEqual(res_res["effective_regime"], "volatility_alert")
        self.assertEqual(res_res["interval_minutes"], 60)


class TestPerformanceEvaluator(unittest.TestCase):
    def test_win_lose_and_highlights(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t_dir = Path(tmp) / "trades"
            win = performance_evaluator.evaluate_trade(
                trade_id="T_WIN",
                ticker="005930.KS",
                strategy_id="SM01",
                entry_date="2026-11-01",
                exit_date="2026-12-01",
                invested_krw=10_000_000,
                pnl_krw=2_000_000,  # +20%
                is_surge_asset=True,
                bok_annual_rate_pct=3.0,
                save=False,
            )
            self.assertEqual(win["verdict"], "WIN")
            self.assertGreater(win["excess_return_pct_pt"], 19.0)
            self.assertGreater(win["excess_return_krw"], 1_900_000)
            self.assertIn("HIGHLIGHT_SURGE_CAPTURE", win["highlights"])

            # Exactly equal or below BOK period rate -> LOSE
            lose = performance_evaluator.evaluate_trade(
                trade_id="T_LOSE",
                ticker="035720.KS",
                strategy_id="SM03",
                entry_date="2026-11-01",
                exit_date="2026-12-01",
                invested_krw=10_000_000,
                pnl_krw=-500_000,
                entry_drawdown_pct=-12.5,
                averaged_down=True,
                invalidation_violated=True,
                bok_annual_rate_pct=3.0,
                save=False,
            )
            self.assertEqual(lose["verdict"], "LOSE")
            self.assertLess(lose["excess_return_pct_pt"], 0.0)
            self.assertIn("HIGHLIGHT_CRASH_BUY", lose["highlights"])
            self.assertTrue(lose["crash_buy_audit"]["averaged_down"])

            # Save both and test periodic settlement
            performance_evaluator.save_json(t_dir / "T_WIN.json", win)
            performance_evaluator.save_json(t_dir / "T_LOSE.json", lose)
            settle = performance_evaluator.run_periodic_settlement(
                period_type="monthly",
                period_label="2026-12",
                start_date="2026-12-01",
                end_date="2026-12-31",
                bok_annual_rate_pct=3.0,
                trades_dir=t_dir,
                save=False,
            )
            self.assertEqual(settle["trade_count"], 2)
            self.assertEqual(settle["win_count"], 1)
            self.assertEqual(settle["verdict"], "WIN")
            self.assertEqual(settle["highlights"]["HIGHLIGHT_SURGE_CAPTURE"], ["T_WIN"])
            self.assertEqual(settle["highlights"]["HIGHLIGHT_CRASH_BUY"], ["T_LOSE"])


class TestLessonsMemory(unittest.TestCase):
    def test_conflict_detection_and_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lessons_path = Path(tmp) / "lessons.json"
            missed_path = Path(tmp) / "missed.json"

            lessons_memory.record_lesson(
                "gain", "low_pbr", "T1", "SM01", "normal", "Worked in recovery", path=lessons_path
            )
            lessons_memory.record_lesson(
                "loss", "low_pbr", "T2", "SM01", "volatility_alert", "Value trap in downturn", path=lessons_path
            )

            conflicts = lessons_memory.detect_conflicts(path=lessons_path)
            self.assertEqual(len(conflicts), 1)
            self.assertEqual(conflicts[0]["factor_key"], "low_pbr")
            self.assertFalse(conflicts[0]["has_resolution"])

            lessons_memory.resolve_conflict(
                factor_key="low_pbr",
                resolution_strategy="composite_filter",
                rule_summary="Require positive FCF and ROE > WACC",
                required_filters=["FCF > 0", "ROE > WACC"],
                path=lessons_path,
            )
            conflicts_after = lessons_memory.detect_conflicts(path=lessons_path)
            self.assertTrue(conflicts_after[0]["has_resolution"])

            ms = lessons_memory.record_missed_surge(
                missed_surge_id="MS_01",
                ticker="000660.KS",
                surge_date="2026-12-20",
                surge_return_pct=31.2,
                pre_surge_signals=["HBM export surge"],
                proposed_new_sources=["customs_trade_scraper"],
                path=missed_path,
            )
            self.assertEqual(ms["tag"], "MISSED_SURGE_ANALYSIS")


class TestUpgradeManager(unittest.TestCase):
    def test_upgrade_lifecycle_and_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_path = Path(tmp) / "proposals.json"
            c_path = Path(tmp) / "changelog.json"

            # Evidence required
            with self.assertRaises(ValueError):
                upgrade_manager.create_proposal(
                    "UP_BAD", "M02_Analyzer", "No evidence", "Summary", evidence_ids=[], proposals_path=p_path
                )

            upgrade_manager.create_proposal(
                "UP_01",
                "M03_Strategy",
                "Tighten stop on SM03",
                "Adjust ATR multiplier",
                evidence_ids=["T_LOSE"],
                previous_snapshot={"atr_mult": 2.0},
                proposed_patch={"atr_mult": 1.5},
                proposals_path=p_path,
            )

            # Cannot apply before validation
            with patch.object(upgrade_manager, "_any_market_regular_open", return_value=False):
                with self.assertRaises(RuntimeError):
                    upgrade_manager.apply_proposal("UP_01", proposals_path=p_path, changelog_path=c_path)

            upgrade_manager.record_validation("UP_01", oos_passed=True, backtest_passed=True, proposals_path=p_path)

            # Cannot apply during regular market hours
            with patch.object(upgrade_manager, "_any_market_regular_open", return_value=True):
                with self.assertRaises(RuntimeError):
                    upgrade_manager.apply_proposal("UP_01", proposals_path=p_path, changelog_path=c_path)

            # Apply after hours
            with patch.object(upgrade_manager, "_any_market_regular_open", return_value=False):
                applied = upgrade_manager.apply_proposal("UP_01", proposals_path=p_path, changelog_path=c_path)
            self.assertEqual(applied["new_version"], "1.0.1")

            # Rollback
            rb = upgrade_manager.rollback_proposal("UP_01", proposals_path=p_path, changelog_path=c_path)
            self.assertEqual(rb["restored_version"], "1.0.0")
            self.assertEqual(rb["restored_snapshot"], {"atr_mult": 2.0})


class TestMonitorCycle(unittest.TestCase):
    def test_cycle_wake_up_routing_and_skip_until_next_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            st_path = tmp_path / "cycle_state.json"
            c_dir = tmp_path / "cycles"
            p_path = tmp_path / "proposals.json"

            # 1. Normal market close wakes M04_PaperTrading
            t1 = datetime.fromisoformat("2026-12-30T15:40:00+09:00")
            res1 = monitor_cycle.run_cycle(
                regime="normal",
                market_close=True,
                dry_run=True,
                now=t1,
                state_path=st_path,
                cycles_dir=c_dir,
                proposals_path=p_path,
            )
            self.assertEqual(res1["status"], "completed")
            self.assertIn("normal_market_close", res1["triggers"])
            self.assertEqual(
                [d["target_module"] for d in res1["wake_up_dispatches"]],
                ["M04_PaperTrading"],
            )

            # 2. Normal tick before next_check_kst is skipped
            t2 = datetime.fromisoformat("2026-12-30T15:55:00+09:00")
            res2 = monitor_cycle.run_cycle(
                regime="normal",
                dry_run=True,
                now=t2,
                state_path=st_path,
                cycles_dir=c_dir,
                proposals_path=p_path,
            )
            self.assertEqual(res2["status"], "skipped_until_next_check")

            # 3. Escalated event_surge runs immediately even before next_check_kst and wakes M01, M03, M05
            res3 = monitor_cycle.run_cycle(
                regime="event_surge",
                dry_run=True,
                now=t2,
                state_path=st_path,
                cycles_dir=c_dir,
                proposals_path=p_path,
            )
            self.assertEqual(res3["status"], "completed")
            self.assertIn("event_surge", res3["triggers"])
            self.assertEqual(
                [d["target_module"] for d in res3["wake_up_dispatches"]],
                ["M01_Scraper", "M03_Strategy", "M05_InvestmentExecutor"],
            )

    def test_r1_blocks_synthetic_and_fallback_in_m06(self) -> None:
        from common import DataOriginGuardError

        for bad_origin in ("SYNTHETIC", "FALLBACK"):
            with self.assertRaises(DataOriginGuardError):
                performance_evaluator.evaluate_trade(
                    trade_id="T_BAD",
                    ticker="005930.KS",
                    strategy_id="SM01",
                    entry_date="2026-11-01",
                    exit_date="2026-12-01",
                    invested_krw=1_000_000,
                    pnl_krw=50_000,
                    save=False,
                    data_origin=bad_origin,
                )
            with self.assertRaises(DataOriginGuardError):
                upgrade_manager.create_proposal(
                    proposal_id="UP_BAD",
                    target_module="M03_Strategy",
                    title="Bad origin",
                    change_summary="Should block",
                    evidence_ids=["T_BAD"],
                    data_origin=bad_origin,
                )

    def test_r4_cycle_lock_retry_m05_block_and_upgrade_hashes(self) -> None:
        import json as _json
        import subprocess as _sp

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            st_path = tmp_p / "cycle_state.json"
            c_dir = tmp_p / "cycles"
            p_path = tmp_p / "proposals.json"
            l_path = tmp_p / "cycle.lock"
            blk_path = tmp_p / "m06_block_signal.json"

            # 1. Active lock causes locked_skip
            lock = monitor_cycle.CycleFileLock(l_path, stale_seconds=600.0)
            self.assertTrue(lock.acquire())
            try:
                skipped = monitor_cycle.run_cycle(
                    regime="normal",
                    dry_run=True,
                    force=True,
                    state_path=st_path,
                    cycles_dir=c_dir,
                    proposals_path=p_path,
                    lock_path=l_path,
                    m05_block_path=blk_path,
                )
                self.assertEqual(skipped["status"], "locked_skip")
            finally:
                lock.release()

            # 2. Timeout retry backoff + M05 block propagation
            sleeps: list[float] = []
            with patch("monitor_cycle.subprocess.run", side_effect=_sp.TimeoutExpired(cmd="x", timeout=1)):
                res = monitor_cycle._dispatch_task(
                    {"target_module": "M01_Scraper", "cwd": str(tmp_p), "command": ["python", "-V"]},
                    timeout_seconds=1,
                    dry_run=False,
                    max_retries=2,
                    backoff_seconds=0.5,
                    sleep_fn=sleeps.append,
                )
            self.assertEqual(res["status"], "timeout")
            self.assertEqual(res["attempts"], 3)
            self.assertEqual(sleeps, [0.5, 1.0])

            blk = monitor_cycle._propagate_m05_block_if_failed([res], cycle_id="cyc_1", block_path=blk_path)
            self.assertIsNotNone(blk)
            self.assertTrue(_json.loads(blk_path.read_text(encoding="utf-8"))["blocked"])

            # 3. Upgrade manager snapshot hash & changelog integrity
            up_p = tmp_p / "up_proposals.json"
            ch_p = tmp_p / "changelog.json"
            upgrade_manager.create_proposal(
                proposal_id="UP_HASH_1",
                target_module="M03_Strategy",
                title="Hash check",
                change_summary="Verify snapshot hash",
                evidence_ids=["T_WIN"],
                previous_snapshot={"threshold": 0.1},
                proposed_patch={"threshold": 0.2},
                proposals_path=up_p,
            )
            upgrade_manager.record_validation("UP_HASH_1", True, True, "OOS+BT OK", proposals_path=up_p)
            applied = upgrade_manager.apply_proposal(
                "UP_HASH_1", force_after_hours=True, proposals_path=up_p, changelog_path=ch_p
            )
            self.assertIn("previous_snapshot_hash", applied)
            self.assertIn("applied_patch_hash", applied)

            rolled = upgrade_manager.rollback_proposal(
                "UP_HASH_1", reason="Verify rollback hash", proposals_path=up_p, changelog_path=ch_p
            )
            self.assertEqual(rolled["restored_snapshot_hash"], applied["previous_snapshot_hash"])


if __name__ == "__main__":
    unittest.main()
