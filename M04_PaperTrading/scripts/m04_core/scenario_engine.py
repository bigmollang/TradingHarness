"""Scenario engine for representative, exceptional, and discovered market scenarios."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from .m01_data_provider import fetch_m01_market_series, generate_calibrated_bars
from .models import MarketBar, ScenarioSpec

M04_ROOT = Path(__file__).resolve().parents[2]
DISCOVERED_PATH = M04_ROOT / "scenarios" / "discovered_scenarios.json"


def _apply_stress_shock(
    bars: list[MarketBar],
    shock_start_idx: int,
    shock_days: int,
    total_drop_pct: float,
    adtv_multiplier: float = 1.0,
    fx_multiplier: float = 1.0,
    rate_delta: float = 0.0,
) -> list[MarketBar]:
    """Overlay a realistic stress shock onto a baseline bar series."""
    out: list[MarketBar] = []
    per_day_factor = (1.0 + total_drop_pct) ** (1.0 / max(1, shock_days))
    cum_price_scale = 1.0

    for idx, bar in enumerate(bars):
        in_shock = shock_start_idx <= idx < (shock_start_idx + shock_days)
        after_shock = idx >= (shock_start_idx + shock_days)
        if in_shock:
            cum_price_scale *= per_day_factor

        scale = cum_price_scale if (in_shock or after_shock) else 1.0
        adtv_scale = adtv_multiplier if in_shock else (0.75 if after_shock and adtv_multiplier < 1.0 else 1.0)
        fx_scale = fx_multiplier if (in_shock or after_shock) else 1.0
        rate_add = rate_delta if (in_shock or after_shock) else 0.0

        out.append(
            replace(
                bar,
                open=round(bar.open * scale, 2),
                high=round(bar.high * scale, 2),
                low=round(bar.low * scale, 2),
                close=round(bar.close * scale, 2),
                adtv=round(max(1e7, bar.adtv * adtv_scale), 2),
                fx_rate=round(bar.fx_rate * fx_scale, 2),
                rate_pct=round(bar.rate_pct + rate_add, 2),
            )
        )
    return out


def _select_iteration_window(
    bars: list[MarketBar],
    window_len: int,
    iteration: int,
    ticker: str,
    data_source: str,
) -> tuple[list[MarketBar], str]:
    """Select a distinct data window per iteration while preserving scenario type."""
    if iteration <= 0:
        return bars[-window_len:], data_source

    # If M01 supplied enough historical bars, shift backward by 25 bars per iteration
    shift = (iteration * 25) % max(1, len(bars) - window_len + 1)
    if len(bars) >= window_len + 25 and shift > 0:
        end_idx = len(bars) - shift
        start_idx = max(0, end_idx - window_len)
        return bars[start_idx:end_idx], f"{data_source}_win{iteration}"

    # Otherwise generate an iteration-shifted calibrated series anchored to M01 price/ADTV
    anchor_price = bars[min(iteration * 5, len(bars) - 1)].close
    anchor_adtv = sum(b.adtv for b in bars[:20]) / min(20, len(bars))
    shifted_bars = generate_calibrated_bars(
        start_price=anchor_price,
        num_days=window_len,
        annual_drift=0.08 + 0.03 * ((iteration % 3) - 1),
        annual_vol=0.20 + 0.03 * (iteration % 3),
        seed=9000 + iteration * 137 + len(ticker),
        base_adtv=anchor_adtv,
    )
    return shifted_bars, f"{data_source}_iter{iteration}"


def build_representative_scenarios(
    ticker: str = "KRX:005930",
    source: str = "auto",
    iteration: int = 0,
) -> list[ScenarioSpec]:
    """Build the 5 representative market regime scenarios anchored to M01 data."""
    base_bars, data_source = fetch_m01_market_series(ticker=ticker, source=source, min_bars=120 + iteration * 25)
    window_bars, window_src = _select_iteration_window(base_bars, 120, iteration, ticker, data_source)
    anchor_price = window_bars[0].close
    anchor_adtv = sum(b.adtv for b in window_bars[:20]) / min(20, len(window_bars))

    configs = [
        ("REP_BULL_TREND", "Goldilocks Bull Trend", "BULL", "Low-vol steady uptrend (+22% ann, 14% vol)", 0.22, 0.14, 0.0, 3.0, 2.2, 1320.0, 101),
        ("REP_BEAR_RECESSION", "Recession Bear Market", "BEAR", "Sustained macro contraction (-24% ann, 26% vol)", -0.24, 0.26, 0.0, 4.5, 3.0, 1410.0, 102),
        ("REP_STAGFLATION", "Stagflation Regime", "STAGFLATION", "High inflation & sluggish equity (-8% ann, 22% vol)", -0.08, 0.22, 0.0, 5.0, 4.6, 1430.0, 103),
        ("REP_SIDEWAYS_RANGE", "Sideways Mean-Reverting", "SIDEWAYS", "Range-bound mean-reverting market (0% drift, 15% vol)", 0.00, 0.15, 0.18, 3.25, 2.4, 1350.0, 104),
        ("REP_HIGH_VOL_ROTATION", "High-Vol Sector Rotation", "HIGH_VOL", "Elevated volatility & sharp swings (+6% ann, 32% vol)", 0.06, 0.32, 0.04, 3.75, 2.9, 1375.0, 105),
    ]

    scenarios: list[ScenarioSpec] = []
    for sid, name, regime, desc, drift, vol, mr, rate, cpi, fx, base_seed in configs:
        iter_seed = base_seed + (iteration * 1000)
        bars = generate_calibrated_bars(
            start_price=anchor_price,
            num_days=120,
            annual_drift=drift,
            annual_vol=vol,
            seed=iter_seed,
            base_adtv=anchor_adtv,
            fx_rate=fx,
            rate_pct=rate,
            cpi_yoy=cpi,
            mean_reversion=mr,
        )
        scenarios.append(
            ScenarioSpec(
                scenario_id=sid,
                name=name,
                category="REPRESENTATIVE",
                regime=regime,
                description=desc,
                ticker=ticker,
                data_source=f"{data_source}_anchored_iter{iteration}" if iteration > 0 else f"{data_source}_anchored",
                bars=bars,
                metadata={"annual_drift": drift, "annual_vol": vol, "iteration": iteration, "seed": iter_seed},
            )
        )

    # Also include the raw M01 real-data window as a live/actual baseline scenario
    scenarios.append(
        ScenarioSpec(
            scenario_id="REP_M01_ACTUAL_WINDOW",
            name="M01 Actual Market Window",
            category="REPRESENTATIVE",
            regime="ACTUAL",
            description="Unmodified trailing market series supplied by M01_Scraper",
            ticker=ticker,
            data_source=window_src,
            bars=window_bars,
            metadata={"bars": len(window_bars), "iteration": iteration},
        )
    )
    return scenarios


def build_exceptional_scenarios(
    ticker: str = "KRX:005930",
    source: str = "auto",
    iteration: int = 0,
) -> list[ScenarioSpec]:
    """Build the 4 exceptional tail-risk stress scenarios anchored to M01 data."""
    base_bars, data_source = fetch_m01_market_series(ticker=ticker, source=source, min_bars=120 + iteration * 25)
    window_bars, _ = _select_iteration_window(base_bars, 120, iteration, ticker, data_source)
    shift = (iteration * 7) % 25

    flash_bars = _apply_stress_shock(
        window_bars, shock_start_idx=55 - shift, shock_days=4, total_drop_pct=-0.16, adtv_multiplier=0.25
    )
    rate_bars = _apply_stress_shock(
        window_bars, shock_start_idx=45 - shift // 2, shock_days=10, total_drop_pct=-0.12, adtv_multiplier=0.80, rate_delta=1.75
    )
    fx_bars = _apply_stress_shock(
        window_bars, shock_start_idx=50 - shift // 2, shock_days=8, total_drop_pct=-0.11, adtv_multiplier=0.65, fx_multiplier=1.14
    )
    gap_bars = _apply_stress_shock(
        window_bars, shock_start_idx=60 - shift, shock_days=1, total_drop_pct=-0.20, adtv_multiplier=1.50
    )

    return [
        ScenarioSpec(
            scenario_id="EXC_FLASH_CRASH_LIQUIDITY",
            name="Flash Crash & Liquidity Freeze",
            category="EXCEPTIONAL",
            regime="CRISIS",
            description="Sudden -16% 4-day crash with 75% ADTV contraction",
            ticker=ticker,
            data_source=f"{data_source}_stress",
            bars=flash_bars,
            metadata={"shock_drop_pct": -16.0, "adtv_mult": 0.25},
        ),
        ScenarioSpec(
            scenario_id="EXC_RATE_SHOCK",
            name="Interest Rate Spike Shock",
            category="EXCEPTIONAL",
            regime="CRISIS",
            description="Rapid +175bps rate hike & -12% valuation compression",
            ticker=ticker,
            data_source=f"{data_source}_stress",
            bars=rate_bars,
            metadata={"rate_delta": 1.75, "shock_drop_pct": -12.0},
        ),
        ScenarioSpec(
            scenario_id="EXC_FX_CRISIS",
            name="FX Spike Crisis (USD/KRW +14%)",
            category="EXCEPTIONAL",
            regime="CRISIS",
            description="14% currency depreciation with foreign outflow drawdown",
            ticker=ticker,
            data_source=f"{data_source}_stress",
            bars=fx_bars,
            metadata={"fx_mult": 1.14, "shock_drop_pct": -11.0},
        ),
        ScenarioSpec(
            scenario_id="EXC_EARNINGS_GAP_SHOCK",
            name="Overnight Earnings Gap-Down (-20%)",
            category="EXCEPTIONAL",
            regime="CRISIS",
            description="Single-bar -20% gap down testing stop-loss & sizing",
            ticker=ticker,
            data_source=f"{data_source}_stress",
            bars=gap_bars,
            metadata={"shock_drop_pct": -20.0},
        ),
    ]


def load_discovered_scenarios(path: Path | None = None) -> list[ScenarioSpec]:
    """Load dynamically discovered market scenarios from JSON."""
    target = path or DISCOVERED_PATH
    if not target.exists():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return []

    specs: list[ScenarioSpec] = []
    for item in raw.get("scenarios", []):
        bars = [MarketBar(**b) for b in item.get("bars", [])]
        if len(bars) < 20:
            continue
        specs.append(
            ScenarioSpec(
                scenario_id=item["scenario_id"],
                name=item["name"],
                category="DISCOVERED",
                regime=item.get("regime", "HIGH_VOL"),
                description=item.get("description", ""),
                ticker=item.get("ticker", "KRX:005930"),
                data_source=item.get("data_source", "m01_discovered"),
                bars=bars,
                metadata=item.get("metadata", {}),
            )
        )
    return specs


def save_discovered_scenario(spec: ScenarioSpec, path: Path | None = None) -> bool:
    """Persist a newly identified scenario if its ID is not already registered."""
    target = path or DISCOVERED_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {"scenarios": []}
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
        except Exception:
            existing = {"scenarios": []}

    ids = {s.get("scenario_id") for s in existing.get("scenarios", [])}
    if spec.scenario_id in ids:
        return False

    existing.setdefault("scenarios", []).append(
        {
            "scenario_id": spec.scenario_id,
            "name": spec.name,
            "category": spec.category,
            "regime": spec.regime,
            "description": spec.description,
            "ticker": spec.ticker,
            "data_source": spec.data_source,
            "metadata": spec.metadata,
            "bars": [b.__dict__ for b in spec.bars],
        }
    )
    target.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def build_all_scenarios(
    ticker: str = "KRX:005930",
    source: str = "auto",
    include_discovered: bool = True,
    iteration: int = 0,
) -> list[ScenarioSpec]:
    """Return representative + exceptional + discovered scenarios for a given iteration."""
    all_specs = build_representative_scenarios(ticker=ticker, source=source, iteration=iteration)
    all_specs.extend(build_exceptional_scenarios(ticker=ticker, source=source, iteration=iteration))
    if include_discovered:
        all_specs.extend(load_discovered_scenarios())
    return all_specs
