"""Performance evaluator for M06_Monitor.

Benchmarks every closed trade and periodic settlement (monthly, quarterly,
semi-annual, annual) against the Bank of Korea (BOK) Base Rate retrieved via
M01_Scraper/scrapers/ecos_scraper.py (with config fallback).

Computes:
  - WIN / LOSE verdict (WIN iff R_trade > R_BOK_period)
  - Excess return in %p and KRW
  - Mandatory highlights: HIGHLIGHT_SURGE_CAPTURE and HIGHLIGHT_CRASH_BUY
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from common import (
    MODULE_ROOT,
    ensure_m01_on_path,
    guard_evaluation_data_origin,
    load_config,
    load_json,
    save_json,
)

TRADES_DIR = MODULE_ROOT / "evaluations" / "trades"
SETTLEMENTS_DIR = MODULE_ROOT / "evaluations" / "settlements"


def fetch_bok_base_rate(config_path: Path | None = None, allow_live: bool = True) -> dict[str, Any]:
    """Fetch latest BOK Base Rate (%) via M01 ecos_scraper, falling back to monitor_config.json."""
    cfg = load_config(config_path)
    bm = cfg["benchmark"]
    fallback_rate = float(bm["fallback_annual_rate_pct"])

    if not allow_live:
        return {"annual_rate_pct": fallback_rate, "source": "config_fallback", "date": None}

    api_key = os.environ.get("ECOS_API_KEY", "").strip()
    if not api_key or not ensure_m01_on_path():
        return {
            "annual_rate_pct": fallback_rate,
            "source": "config_fallback",
            "reason": "ECOS_API_KEY not set or M01_Scraper unavailable",
            "date": None,
        }

    try:
        import ecos_scraper  # type: ignore[import-not-found]

        end_ym = datetime.now().strftime("%Y%m")
        start_ym = (datetime.now() - timedelta(days=365)).strftime("%Y%m")
        rows = ecos_scraper.fetch_statistics(
            api_key=api_key,
            stat_code=bm["ecos_stat_code"],
            cycle=bm["ecos_cycle"],
            start_date=start_ym,
            end_date=end_ym,
            item_code=bm["ecos_item_code"],
        )
        if rows:
            latest = rows[-1]
            val = float(latest["DATA_VALUE"])
            return {
                "annual_rate_pct": val,
                "source": "ecos_live",
                "date": latest.get("TIME"),
            }
    except Exception as exc:
        return {
            "annual_rate_pct": fallback_rate,
            "source": "config_fallback",
            "reason": f"ECOS fetch failed: {exc}",
            "date": None,
        }

    return {
        "annual_rate_pct": fallback_rate,
        "source": "config_fallback",
        "reason": "Empty ECOS response",
        "date": None,
    }


def compute_period_bok_return(annual_rate_pct: float, holding_days: int, day_count_basis: int = 365) -> float:
    """Convert annual BOK base rate (%) to holding-period return ratio (e.g. 0.015 for 1.5%)."""
    if holding_days <= 0:
        holding_days = 1
    annual_ratio = annual_rate_pct / 100.0
    return (1.0 + annual_ratio) ** (holding_days / float(day_count_basis)) - 1.0


def evaluate_trade(
    trade_id: str,
    ticker: str,
    strategy_id: str,
    entry_date: str,
    exit_date: str,
    invested_krw: float,
    pnl_krw: float,
    entry_reason: str = "",
    exit_reason: str = "",
    is_surge_asset: bool = False,
    market_surge_pct: float | None = None,
    entry_drawdown_pct: float | None = None,
    averaged_down: bool = False,
    invalidation_violated: bool = False,
    bok_annual_rate_pct: float | None = None,
    allow_live_ecos: bool = False,
    save: bool = True,
    config_path: Path | None = None,
    data_origin: str = "LIVE",
) -> dict[str, Any]:
    """Evaluate a single closed trade against the BOK Base Rate benchmark."""
    normalized_origin = guard_evaluation_data_origin(data_origin, context=f"M06.evaluate_trade:{trade_id}")
    if invested_krw <= 0:
        raise ValueError(f"invested_krw must be positive, got {invested_krw}")

    cfg = load_config(config_path)
    hl_cfg = cfg["highlights"]
    day_basis = int(cfg["benchmark"].get("day_count_basis", 365))

    d_entry = date.fromisoformat(entry_date[:10])
    d_exit = date.fromisoformat(exit_date[:10])
    holding_days = max(1, (d_exit - d_entry).days)

    if bok_annual_rate_pct is None:
        bok_info = fetch_bok_base_rate(config_path=config_path, allow_live=allow_live_ecos)
        annual_bok_pct = float(bok_info["annual_rate_pct"])
        bok_source = bok_info["source"]
    else:
        annual_bok_pct = float(bok_annual_rate_pct)
        bok_source = "explicit"

    trade_return_ratio = pnl_krw / invested_krw
    trade_return_pct = trade_return_ratio * 100.0

    bok_period_ratio = compute_period_bok_return(annual_bok_pct, holding_days, day_basis)
    bok_period_pct = bok_period_ratio * 100.0
    bok_benchmark_krw = invested_krw * bok_period_ratio

    verdict = "WIN" if trade_return_ratio > bok_period_ratio else "LOSE"
    excess_return_pct_pt = (trade_return_ratio - bok_period_ratio) * 100.0
    excess_return_krw = pnl_krw - bok_benchmark_krw

    highlights: list[str] = []
    surge_captured = verdict == "WIN" and (
        is_surge_asset
        or (market_surge_pct is not None and market_surge_pct >= float(hl_cfg["market_surge_threshold_pct"]))
        or trade_return_pct >= float(hl_cfg["surge_capture_min_return_pct"])
    )
    if surge_captured:
        highlights.append("HIGHLIGHT_SURGE_CAPTURE")

    crash_bought = verdict == "LOSE" and (
        (entry_drawdown_pct is not None and entry_drawdown_pct <= float(hl_cfg["crash_buy_entry_drawdown_pct"]))
        or averaged_down
        or invalidation_violated
    )
    if crash_bought:
        highlights.append("HIGHLIGHT_CRASH_BUY")

    record: dict[str, Any] = {
        "trade_id": trade_id,
        "data_origin": normalized_origin,
        "ticker": ticker,
        "strategy_id": strategy_id,
        "entry_date": entry_date[:10],
        "exit_date": exit_date[:10],
        "holding_days": holding_days,
        "invested_krw": round(invested_krw, 2),
        "pnl_krw": round(pnl_krw, 2),
        "trade_return_pct": round(trade_return_pct, 4),
        "benchmark": {
            "name": "BOK_BASE_RATE",
            "annual_rate_pct": round(annual_bok_pct, 4),
            "period_rate_pct": round(bok_period_pct, 4),
            "benchmark_krw": round(bok_benchmark_krw, 2),
            "source": bok_source,
        },
        "verdict": verdict,
        "excess_return_pct_pt": round(excess_return_pct_pt, 4),
        "excess_return_krw": round(excess_return_krw, 2),
        "highlights": highlights,
        "crash_buy_audit": {
            "entry_drawdown_pct": entry_drawdown_pct,
            "averaged_down": averaged_down,
            "invalidation_violated": invalidation_violated,
        } if crash_bought else None,
        "entry_reason": entry_reason,
        "exit_reason": exit_reason,
        "evaluated_at": datetime.now().isoformat(timespec="seconds"),
    }

    if save:
        save_json(TRADES_DIR / f"{trade_id}.json", record)

    return record


def run_periodic_settlement(
    period_type: str,
    period_label: str,
    start_date: str,
    end_date: str,
    bok_annual_rate_pct: float | None = None,
    trades_dir: Path | None = None,
    save: bool = True,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Aggregate closed trade evaluations for monthly/quarterly/semi_annual/annual settlement."""
    valid_types = {"monthly", "quarterly", "semi_annual", "annual"}
    if period_type not in valid_types:
        raise ValueError(f"Invalid period_type {period_type!r}. Must be one of {sorted(valid_types)}")

    cfg = load_config(config_path)
    day_basis = int(cfg["benchmark"].get("day_count_basis", 365))
    t_dir = trades_dir or TRADES_DIR

    d_start = date.fromisoformat(start_date[:10])
    d_end = date.fromisoformat(end_date[:10])
    period_days = max(1, (d_end - d_start).days + 1)

    if bok_annual_rate_pct is None:
        bok_info = fetch_bok_base_rate(config_path=config_path, allow_live=False)
        annual_bok_pct = float(bok_info["annual_rate_pct"])
    else:
        annual_bok_pct = float(bok_annual_rate_pct)

    period_bok_ratio = compute_period_bok_return(annual_bok_pct, period_days, day_basis)

    matched_trades: list[dict[str, Any]] = []
    if t_dir.is_dir():
        for fp in sorted(t_dir.glob("*.json")):
            data = load_json(fp)
            if not data:
                continue
            guard_evaluation_data_origin(
                str(data.get("data_origin", "LIVE")),
                context=f"M06.settlement:{data.get('trade_id', fp.name)}",
            )
            ex = data.get("exit_date", "")[:10]
            if start_date[:10] <= ex <= end_date[:10]:
                matched_trades.append(data)

    total_invested = sum(float(t["invested_krw"]) for t in matched_trades)
    total_pnl = sum(float(t["pnl_krw"]) for t in matched_trades)
    wins = [t for t in matched_trades if t["verdict"] == "WIN"]
    losses = [t for t in matched_trades if t["verdict"] == "LOSE"]

    portfolio_return_ratio = (total_pnl / total_invested) if total_invested > 0 else 0.0
    verdict = "WIN" if (matched_trades and portfolio_return_ratio > period_bok_ratio) else "LOSE"
    bok_benchmark_krw = total_invested * period_bok_ratio
    excess_pct_pt = (portfolio_return_ratio - period_bok_ratio) * 100.0 if matched_trades else 0.0
    excess_krw = total_pnl - bok_benchmark_krw if matched_trades else 0.0

    surge_captures = [t["trade_id"] for t in matched_trades if "HIGHLIGHT_SURGE_CAPTURE" in t.get("highlights", [])]
    crash_buys = [t["trade_id"] for t in matched_trades if "HIGHLIGHT_CRASH_BUY" in t.get("highlights", [])]

    settlement = {
        "settlement_id": f"{period_type}_{period_label}",
        "period_type": period_type,
        "period_label": period_label,
        "start_date": start_date[:10],
        "end_date": end_date[:10],
        "period_days": period_days,
        "trade_count": len(matched_trades),
        "win_count": len(wins),
        "lose_count": len(losses),
        "win_rate_pct": round((len(wins) / len(matched_trades)) * 100.0, 2) if matched_trades else 0.0,
        "total_invested_krw": round(total_invested, 2),
        "total_pnl_krw": round(total_pnl, 2),
        "portfolio_return_pct": round(portfolio_return_ratio * 100.0, 4),
        "benchmark_bok_period_pct": round(period_bok_ratio * 100.0, 4),
        "verdict": verdict,
        "excess_return_pct_pt": round(excess_pct_pt, 4),
        "excess_return_krw": round(excess_krw, 2),
        "highlights": {
            "HIGHLIGHT_SURGE_CAPTURE": surge_captures,
            "HIGHLIGHT_CRASH_BUY": crash_buys,
        },
        "settled_at": datetime.now().isoformat(timespec="seconds"),
    }

    if save:
        save_json(SETTLEMENTS_DIR / f"{period_type}_{period_label}.json", settlement)

    return settlement


def main() -> None:
    parser = argparse.ArgumentParser(description="M06_Monitor trade & periodic performance evaluator.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_trade = sub.add_parser("evaluate-trade", help="Evaluate a single closed trade")
    p_trade.add_argument("--trade-id", required=True)
    p_trade.add_argument("--ticker", required=True)
    p_trade.add_argument("--strategy-id", required=True)
    p_trade.add_argument("--entry-date", required=True)
    p_trade.add_argument("--exit-date", required=True)
    p_trade.add_argument("--invested-krw", type=float, required=True)
    p_trade.add_argument("--pnl-krw", type=float, required=True)
    p_trade.add_argument("--entry-reason", default="")
    p_trade.add_argument("--exit-reason", default="")
    p_trade.add_argument("--is-surge-asset", action="store_true")
    p_trade.add_argument("--market-surge-pct", type=float, default=None)
    p_trade.add_argument("--entry-drawdown-pct", type=float, default=None)
    p_trade.add_argument("--averaged-down", action="store_true")
    p_trade.add_argument("--invalidation-violated", action="store_true")
    p_trade.add_argument("--bok-rate", type=float, default=None)
    p_trade.add_argument("--no-save", action="store_true")

    p_settle = sub.add_parser("settle", help="Run periodic settlement")
    p_settle.add_argument("--period-type", required=True, choices=["monthly", "quarterly", "semi_annual", "annual"])
    p_settle.add_argument("--period-label", required=True, help="e.g. 2026-12 or 2026-Q4")
    p_settle.add_argument("--start-date", required=True)
    p_settle.add_argument("--end-date", required=True)
    p_settle.add_argument("--bok-rate", type=float, default=None)
    p_settle.add_argument("--no-save", action="store_true")

    sub.add_parser("demo", help="Run evaluation demo without saving to disk")

    args = parser.parse_args()
    if args.command == "demo":
        win_trade = evaluate_trade(
            trade_id="DEMO_WIN_001",
            ticker="005930.KS",
            strategy_id="SM01",
            entry_date="2026-11-01",
            exit_date="2026-12-15",
            invested_krw=10_000_000,
            pnl_krw=2_200_000,
            is_surge_asset=True,
            save=False,
        )
        lose_trade = evaluate_trade(
            trade_id="DEMO_LOSE_001",
            ticker="035720.KS",
            strategy_id="SM03",
            entry_date="2026-11-10",
            exit_date="2026-12-10",
            invested_krw=10_000_000,
            pnl_krw=-1_200_000,
            entry_drawdown_pct=-15.0,
            averaged_down=True,
            save=False,
        )
        print(json.dumps({"win_trade": win_trade, "lose_trade": lose_trade}, ensure_ascii=False, indent=2))
    elif args.command == "evaluate-trade":
        res = evaluate_trade(
            trade_id=args.trade_id,
            ticker=args.ticker,
            strategy_id=args.strategy_id,
            entry_date=args.entry_date,
            exit_date=args.exit_date,
            invested_krw=args.invested_krw,
            pnl_krw=args.pnl_krw,
            entry_reason=args.entry_reason,
            exit_reason=args.exit_reason,
            is_surge_asset=args.is_surge_asset,
            market_surge_pct=args.market_surge_pct,
            entry_drawdown_pct=args.entry_drawdown_pct,
            averaged_down=args.averaged_down,
            invalidation_violated=args.invalidation_violated,
            bok_annual_rate_pct=args.bok_rate,
            save=not args.no_save,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.command == "settle":
        res = run_periodic_settlement(
            period_type=args.period_type,
            period_label=args.period_label,
            start_date=args.start_date,
            end_date=args.end_date,
            bok_annual_rate_pct=args.bok_rate,
            save=not args.no_save,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
