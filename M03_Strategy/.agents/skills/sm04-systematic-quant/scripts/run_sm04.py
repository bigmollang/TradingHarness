"""SM04 Systematic Quant Strategy Runner (S2M01, S2M02, S2M03)."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m03_core import (
    bollinger_pct_b,
    build_sm04_input,
    format_report,
    load_json_or_default,
    realized_volatility,
    rsi,
    sma,
    write_strategy_report,
    zscore_map,
)


def _gen_series(start: float, drift: float, vol: float, n: int = 220, dip_end: bool = False) -> list[float]:
    """Deterministic synthetic price series for --demo mode."""
    prices = [start]
    for i in range(1, n):
        wave = math.sin(i * 0.25) * vol
        step = drift + wave
        if dip_end and i > n - 8:
            step = -0.018
        prices.append(round(prices[-1] * (1.0 + step), 2))
    return prices


DEFAULT_DEMO: dict[str, Any] = {
    "risk_free_12m_pct": 3.5,
    "s2m01_assets": {
        "SPY": _gen_series(450.0, 0.0010, 0.005),
        "QQQ": _gen_series(380.0, 0.0013, 0.007),
        "EFA": _gen_series(75.0, -0.0002, 0.004),
    },
    "s2m02_universe": [
        {"ticker": "A_TECH", "per": 18.0, "pbr": 2.4, "roe": 22.0, "gpm": 52.0, "debt_ratio": 35.0, "ret_6m": 24.0, "vol_20d": 18.0},
        {"ticker": "B_VALUE", "per": 9.5, "pbr": 0.9, "roe": 14.0, "gpm": 30.0, "debt_ratio": 40.0, "ret_6m": 15.0, "vol_20d": 14.0},
        {"ticker": "C_GROWTH", "per": 38.0, "pbr": 6.0, "roe": 25.0, "gpm": 60.0, "debt_ratio": 60.0, "ret_6m": 32.0, "vol_20d": 32.0},
        {"ticker": "D_LAGGARD", "per": 25.0, "pbr": 2.1, "roe": 6.0, "gpm": 18.0, "debt_ratio": 110.0, "ret_6m": -8.0, "vol_20d": 28.0},
    ],
    "s2m03_swing_assets": {
        "UPTREND_DIP": _gen_series(100.0, 0.0015, 0.004, n=220, dip_end=True),
        "DOWNTREND_TRAP": _gen_series(100.0, -0.0010, 0.004, n=220, dip_end=True),
    },
}


def run_s2m01_trend_dual_momentum(data: dict[str, Any]) -> dict[str, Any]:
    rf = float(data.get("risk_free_12m_pct", 3.5))
    assets = data.get("s2m01_assets", {})
    ranked = []
    for ticker, prices in assets.items():
        if len(prices) < 200:
            continue
        p = prices[-1]
        ma20, ma60, ma120, ma200 = sma(prices, 20), sma(prices, 60), sma(prices, 120), sma(prices, 200)
        aligned = bool(ma20 and ma60 and ma120 and ma200 and ma20 > ma60 > ma120 > ma200)
        ret_3m = ((p / prices[-63]) - 1.0) * 100.0 if len(prices) >= 63 else 0.0
        ret_6m = ((p / prices[-126]) - 1.0) * 100.0 if len(prices) >= 126 else 0.0
        ret_12m = ((p / prices[-200]) - 1.0) * 100.0
        abs_mom_ok = ret_12m > rf
        vol = (realized_volatility(prices, 20) or 0.0) * 100.0
        ranked.append(
            {
                "ticker": ticker,
                "price": p,
                "ma_aligned": aligned,
                "ret_3m_pct": round(ret_3m, 2),
                "ret_6m_pct": round(ret_6m, 2),
                "ret_12m_pct": round(ret_12m, 2),
                "abs_momentum_pass": abs_mom_ok,
                "realized_vol_pct": round(vol, 2),
                "signal": "ENTER_LONG" if (abs_mom_ok and aligned) else ("HOLD_TREND" if abs_mom_ok else "DEFENSIVE_CASH"),
            }
        )
    ranked.sort(key=lambda x: x["ret_12m_pct"], reverse=True)
    return {"strategy": "S2M01_Trend_Dual_Momentum", "ranked_assets": ranked}


def run_s2m02_multi_factor(data: dict[str, Any], top_n: int = 2) -> dict[str, Any]:
    uni = data.get("s2m02_universe", [])
    if not uni:
        return {"strategy": "S2M02_Multi_Factor", "selected": []}

    z_per = zscore_map({u["ticker"]: float(u["per"]) for u in uni}, higher_is_better=False)
    z_pbr = zscore_map({u["ticker"]: float(u["pbr"]) for u in uni}, higher_is_better=False)
    z_roe = zscore_map({u["ticker"]: float(u["roe"]) for u in uni}, higher_is_better=True)
    z_gpm = zscore_map({u["ticker"]: float(u["gpm"]) for u in uni}, higher_is_better=True)
    z_debt = zscore_map({u["ticker"]: float(u["debt_ratio"]) for u in uni}, higher_is_better=False)
    z_mom = zscore_map({u["ticker"]: float(u["ret_6m"]) for u in uni}, higher_is_better=True)
    z_vol = zscore_map({u["ticker"]: float(u["vol_20d"]) for u in uni}, higher_is_better=False)

    scored = []
    for u in uni:
        t = u["ticker"]
        val_s = 0.5 * (z_per[t] + z_pbr[t])
        qual_s = (z_roe[t] + z_gpm[t] + z_debt[t]) / 3.0
        mom_s = z_mom[t]
        lowvol_s = z_vol[t]
        total = 0.30 * val_s + 0.30 * qual_s + 0.25 * mom_s + 0.15 * lowvol_s
        scored.append(
            {
                "ticker": t,
                "composite_z": round(total, 3),
                "value_z": round(val_s, 2),
                "quality_z": round(qual_s, 2),
                "momentum_z": round(mom_s, 2),
                "low_vol_z": round(lowvol_s, 2),
            }
        )
    scored.sort(key=lambda x: x["composite_z"], reverse=True)
    for idx, row in enumerate(scored):
        row["selected"] = idx < top_n
    return {"strategy": "S2M02_Multi_Factor", "top_n": top_n, "rankings": scored}


def run_s2m03_mean_reversion(data: dict[str, Any]) -> dict[str, Any]:
    assets = data.get("s2m03_swing_assets", {})
    signals = []
    for ticker, prices in assets.items():
        if len(prices) < 200:
            continue
        p = prices[-1]
        ma200 = sma(prices, 200) or 0.0
        rsi14 = rsi(prices, 14)
        pct_b = bollinger_pct_b(prices, 20, 2.0)
        uptrend = p > ma200
        oversold = (rsi14 is not None and rsi14 <= 35.0) or (pct_b is not None and pct_b <= 0.10)
        if uptrend and oversold:
            sig = "STAGED_BUY"
        elif not uptrend:
            sig = "AVOID_DOWNTREND"
        else:
            sig = "WAIT"
        signals.append(
            {
                "ticker": ticker,
                "price": p,
                "sma_200": round(ma200, 2),
                "above_sma_200": uptrend,
                "rsi_14": round(rsi14, 2) if rsi14 is not None else None,
                "bollinger_pct_b": round(pct_b, 3) if pct_b is not None else None,
                "signal": sig,
            }
        )
    return {"strategy": "S2M03_Mean_Reversion", "signals": signals}


def run(data: dict[str, Any], strategy: str = "all", top_n: int = 2) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if strategy in ("all", "s2m01"):
        out["S2M01"] = run_s2m01_trend_dual_momentum(data)
    if strategy in ("all", "s2m02"):
        out["S2M02"] = run_s2m02_multi_factor(data, top_n=top_n)
    if strategy in ("all", "s2m03"):
        out["S2M03"] = run_s2m03_mean_reversion(data)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SM04 Systematic Quant strategies.")
    parser.add_argument("--strategy", choices=["all", "s2m01", "s2m02", "s2m03"], default="all")
    parser.add_argument("--source", choices=["demo", "file", "m01-m02"], default="demo")
    parser.add_argument("--cap-tier", choices=["mid-small", "all"], default="mid-small", help="Cap tier for S2M02 discovery.")
    parser.add_argument("--market", choices=["korea", "america"], default="korea", help="Market for mid-small discovery.")
    parser.add_argument("--symbols", help="Comma-separated Yahoo symbols for S2M01/S2M03 (e.g. SPY,QQQ,EFA).")
    parser.add_argument("--tickers", help="Comma-separated TradingView tickers for S2M02.")
    parser.add_argument("--top-n", type=int, default=2, help="Top N stocks for S2M02 Multi-Factor.")
    parser.add_argument("--input", help="Path to JSON input file.")
    parser.add_argument("--demo", action="store_true", help="Run with built-in demo data.")
    parser.add_argument("--output", choices=["table", "json"], default="table")
    parser.add_argument("--no-report", action="store_true", help="Skip saving Markdown report to reports/.")
    parser.add_argument("--reports-dir", help="Optional custom directory for saved reports.")
    args = parser.parse_args()

    if args.source == "m01-m02" and not args.demo:
        sym_list = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
        t_list = [t.strip() for t in args.tickers.split(",") if t.strip()] if args.tickers else None
        data = build_sm04_input(symbols=sym_list, universe_tickers=t_list, cap_tier=args.cap_tier, market=args.market)
    elif args.input and not args.demo:
        data = load_json_or_default(args.input, DEFAULT_DEMO)
    else:
        data = load_json_or_default(None, DEFAULT_DEMO)
    result = run(data, args.strategy, top_n=args.top_n)
    print(format_report("SM04 Systematic Quant", result, args.output))
    if not args.no_report:
        rpath = write_strategy_report("SM04_Systematic_Quant", result, reports_dir=args.reports_dir, source="demo" if args.demo else args.source)
        print(f"[Report Saved] {rpath}", file=sys.stderr)


if __name__ == "__main__":
    main()
