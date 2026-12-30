"""Adapter connecting M03_Strategy definitions to executable M04 paper trading signals."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .indicators import realized_volatility, rsi, sma
from .models import MarketBar

M04_ROOT = Path(__file__).resolve().parents[2]
M03_ROOT = M04_ROOT.parent / "M03_Strategy"
M03_HASH_CACHE = M04_ROOT / ".cache" / "m03_state.json"


@dataclass(frozen=True)
class StrategySpec:
    """Normalized strategy descriptor imported from M03_Strategy."""

    strategy_id: str
    parent_group: str
    title: str
    default_params: dict[str, float]


def compute_m03_fingerprint(m03_root: Path | None = None) -> str:
    """Compute SHA-256 fingerprint of M03_Strategy definitions and skill scripts."""
    root = m03_root or M03_ROOT
    h = hashlib.sha256()
    if not root.exists():
        return "m03_missing"

    targets: list[Path] = []
    manifest = root / "strategy_methods.json"
    if manifest.exists():
        targets.append(manifest)
    skills_dir = root / ".agents" / "skills"
    if skills_dir.exists():
        targets.extend(sorted(skills_dir.rglob("*.py")))

    for path in targets:
        h.update(str(path.relative_to(root)).encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def detect_m03_changes(
    update_cache: bool = False,
    cache_path: Path | None = None,
    m03_root: Path | None = None,
) -> tuple[bool, str, str | None]:
    """Check whether M03_Strategy changed since last recorded validation."""
    current = compute_m03_fingerprint(m03_root)
    target = cache_path or M03_HASH_CACHE
    previous: str | None = None

    if target.exists():
        try:
            previous = json.loads(target.read_text(encoding="utf-8")).get("fingerprint")
        except Exception:
            previous = None

    changed = previous is None or previous != current
    if update_cache:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"fingerprint": current}, indent=2), encoding="utf-8")
    return changed, current, previous


def load_m03_strategies(m03_root: Path | None = None) -> list[StrategySpec]:
    """Load all sub-strategies from M03_Strategy/strategy_methods.json."""
    root = m03_root or M03_ROOT
    manifest = root / "strategy_methods.json"
    if not manifest.exists():
        return _default_strategy_specs()

    data = json.loads(manifest.read_text(encoding="utf-8"))
    specs: list[StrategySpec] = []
    for group in data.get("strategies", []):
        gid = group.get("id", "SM00")
        for child in group.get("children", []):
            cid = child.get("id", "S2M00")
            folder = child.get("folder", cid)
            unique_id = f"{gid}_{folder}"
            specs.append(
                StrategySpec(
                    strategy_id=unique_id,
                    parent_group=gid,
                    title=child.get("title", folder),
                    default_params=_default_params_for(gid, cid),
                )
            )
    return specs or _default_strategy_specs()


def _default_params_for(group_id: str, sub_id: str) -> dict[str, float]:
    defaults: dict[tuple[str, str], dict[str, float]] = {
        ("SM01", "S2M01"): {"lookback": 20.0, "entry_z": -0.5, "base_weight": 0.30},
        ("SM01", "S2M02"): {"lookback": 20.0, "hedge_floor": 0.10, "base_weight": 0.25},
        ("SM01", "S2M03"): {"fast": 10.0, "slow": 30.0, "base_weight": 0.30},
        ("SM02", "S2M01"): {"vol_target": 0.14, "lookback": 20.0, "base_weight": 0.30},
        ("SM02", "S2M02"): {"lookback": 20.0, "base_weight": 0.25},
        ("SM02", "S2M03"): {"fx_threshold": 1380.0, "base_weight": 0.25},
        ("SM03", "S2M01"): {"lookback": 15.0, "base_weight": 0.20},
        ("SM03", "S2M02"): {"lookback": 20.0, "base_weight": 0.25},
        ("SM03", "S2M03"): {"fast": 5.0, "slow": 20.0, "base_weight": 0.25},
        ("SM03", "S2M04"): {"lookback": 10.0, "base_weight": 0.20},
        ("SM04", "S2M01"): {"fast": 10.0, "slow": 40.0, "base_weight": 0.30},
        ("SM04", "S2M02"): {"lookback": 20.0, "base_weight": 0.30},
        ("SM04", "S2M03"): {"rsi_buy": 38.0, "rsi_sell": 65.0, "base_weight": 0.30},
        ("SM05", "S2M01"): {"lookback": 20.0, "base_weight": 0.25},
        ("SM05", "S2M02"): {"vol_target": 0.15, "lookback": 20.0, "base_weight": 0.30},
    }
    return dict(defaults.get((group_id, sub_id), {"lookback": 20.0, "base_weight": 0.25}))


def _default_strategy_specs() -> list[StrategySpec]:
    return [
        StrategySpec("SM01_S2M01_Value_Quality_Long", "SM01", "Value/Quality Long", {"lookback": 20.0, "base_weight": 0.30}),
        StrategySpec("SM04_S2M01_Trend_Dual_Momentum", "SM04", "Trend Dual Momentum", {"fast": 10.0, "slow": 40.0, "base_weight": 0.30}),
        StrategySpec("SM04_S2M03_Mean_Reversion", "SM04", "Mean Reversion", {"rsi_buy": 38.0, "rsi_sell": 65.0, "base_weight": 0.30}),
        StrategySpec("SM05_S2M02_Volatility_Targeting", "SM05", "Volatility Targeting", {"vol_target": 0.15, "lookback": 20.0, "base_weight": 0.30}),
    ]


def build_signal_function(strategy_id: str) -> Callable[[list[MarketBar], dict[str, float]], float]:
    """Return a point-in-time target-weight signal function for a given strategy_id."""

    def signal(history: list[MarketBar], params: dict[str, float]) -> float:
        if len(history) < 15:
            return 0.0
        # Only inspect trailing 64 bars to avoid O(N^2) allocations across long scenarios
        tail = history[-64:]
        closes = [b.close for b in tail]
        cur = tail[-1]
        base_w = params.get("base_weight", 0.25)

        # Trend / Dual Momentum / GARP / Pre-Earnings
        if any(k in strategy_id for k in ("Trend_Dual_Momentum", "GARP", "Pre_Earnings")):
            fast = int(params.get("fast", 10))
            slow = int(params.get("slow", 30))
            if len(history) < slow:
                return 0.0
            return base_w if sma(closes, fast) > sma(closes, slow) else 0.0

        # Mean Reversion / Covered Call / Sideways friendly
        if any(k in strategy_id for k in ("Mean_Reversion", "Covered_Call")):
            r = rsi(closes, 14)
            buy_th = params.get("rsi_buy", 38.0)
            sell_th = params.get("rsi_sell", 65.0)
            if r <= buy_th:
                return base_w
            if r >= sell_th:
                return 0.0
            return base_w * 0.5

        # Volatility Targeting / All-Weather
        if any(k in strategy_id for k in ("Volatility_Targeting", "All_Weather")):
            vol = max(0.05, realized_volatility(closes, int(params.get("lookback", 20)), default=0.20))
            target = params.get("vol_target", 0.15)
            scale = min(1.2, target / vol)
            trend_ok = sma(closes, 10) >= sma(closes, 30) * 0.98
            return round(base_w * scale * (1.0 if trend_ok else 0.4), 4)

        # Long + Inverse Hedge / FX Tactical
        if any(k in strategy_id for k in ("Long_Inverse_Hedge", "FX_Tactical")):
            sma20 = sma(closes, 20)
            fx_th = params.get("fx_threshold", 1380.0)
            if cur.close < sma20 or cur.fx_rate >= fx_th:
                return params.get("hedge_floor", 0.10)
            return base_w

        # Newly discovered candidate strategies
        if "Adaptive_Vol_Breakout" in strategy_id:
            vol = max(0.05, realized_volatility(closes, 20, default=0.20))
            if vol > 0.28:
                return 0.0  # Cash buffer in extreme vol
            return base_w if cur.close > sma(closes, 10) else 0.0

        if "Dual_Band_Mean_Reversion" in strategy_id:
            r = rsi(closes, 10)
            if r <= 32.0:
                return base_w
            if r >= 60.0 or cur.close < sma(closes, 40) * 0.92:
                return 0.0
            return base_w * 0.4

        # Value/Quality, Multi-Factor, Event-Driven baseline with trend & drawdown filter
        lb = int(params.get("lookback", 20))
        sma_lb = sma(closes, lb)
        return base_w if cur.close >= sma_lb * 0.98 else base_w * 0.3

    return signal
