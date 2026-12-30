"""Market regime classification, anomaly-to-scenario identification, and trial cadence."""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from typing import Sequence

from .indicators import bollinger_pct_b, realized_volatility, sma
from .m01_data_provider import fetch_m01_market_series
from .models import MarketBar, RegimeSnapshot, ScenarioSpec, TrialSchedule
from .scenario_engine import save_discovered_scenario

M04_ROOT = Path(__file__).resolve().parents[2]
TRIAL_STATE_PATH = M04_ROOT / ".cache" / "trial_state.json"

# Calculated optimal cadences (see docs/Scenario_Catalog.md for mathematical rationale):
# - 14 calendar days (~10 trading days): half-window of 20-day volatility estimator,
#   balancing early regime shift detection against multiple-testing/p-hacking noise.
# - 90 calendar days (~63 trading days): full quarterly walk-forward recalibration.
ROLLING_TRIAL_DAYS = 14
WALK_FORWARD_DAYS = 90


def analyze_market_regime(
    bars: Sequence[MarketBar],
    ticker: str = "KRX:005930",
    data_source: str = "m01_live",
) -> RegimeSnapshot:
    """Classify current market regime and detect new movement anomalies."""
    if len(bars) < 25:
        raise ValueError("At least 25 bars are required for regime analysis.")

    closes = [b.close for b in bars]
    vol_20 = realized_volatility(closes, 20)
    vol_60 = realized_volatility(closes, min(60, len(closes) - 1))
    vol_10 = realized_volatility(closes, 10)

    sma_20 = sma(closes, 20)
    sma_60 = sma(closes, min(60, len(closes)))
    ret_20 = ((closes[-1] / closes[-21]) - 1.0) * 100.0 if len(closes) >= 21 else 0.0

    recent_10 = closes[-10:]
    peak_10 = max(recent_10)
    dd_10 = ((recent_10[-1] / peak_10) - 1.0) * 100.0 if peak_10 > 0 else 0.0

    # Trailing 60-day return Z-score over last 5 days
    rets_60 = [(closes[i] / closes[i - 1]) - 1.0 for i in range(max(1, len(closes) - 60), len(closes))]
    mean_r = sum(rets_60) / len(rets_60) if rets_60 else 0.0
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in rets_60) / max(1, len(rets_60) - 1)) if len(rets_60) > 1 else 0.01
    recent_5_rets = rets_60[-5:] if len(rets_60) >= 5 else rets_60
    max_abs_z = max((abs((r - mean_r) / std_r) for r in recent_5_rets), default=0.0) if std_r > 1e-12 else 0.0
    latest_z = ((rets_60[-1] - mean_r) / std_r) if (rets_60 and std_r > 1e-12) else 0.0

    pct_b = bollinger_pct_b(closes, 20)

    # Regime classification
    if dd_10 <= -12.0 or vol_20 >= 0.35:
        regime = "CRISIS"
    elif vol_20 >= 0.25:
        regime = "HIGH_VOL"
    elif sma_20 > sma_60 and ret_20 > 3.0:
        regime = "BULL"
    elif sma_20 < sma_60 and ret_20 < -3.0:
        regime = "BEAR"
    elif ret_20 < 0.0 and vol_20 > 0.18:
        regime = "STAGFLATION"
    else:
        regime = "SIDEWAYS"

    anomalies: list[str] = []
    if max_abs_z >= 2.5:
        anomalies.append("TAIL_RETURN_SHOCK")
    if vol_60 > 0 and (vol_10 / vol_60) >= 1.8 and vol_10 >= 0.25:
        anomalies.append("VOLATILITY_REGIME_SHIFT")
    if dd_10 <= -8.0:
        anomalies.append("DRAWDOWN_ACCELERATION")
    if pct_b > 1.15 or pct_b < -0.15:
        anomalies.append("TREND_BREAKOUT_ANOMALY")

    return RegimeSnapshot(
        as_of_date=bars[-1].date,
        ticker=ticker,
        regime=regime,
        annualized_vol_20d=round(vol_20 * 100.0, 2),
        annualized_vol_60d=round(vol_60 * 100.0, 2),
        return_20d_pct=round(ret_20, 2),
        drawdown_10d_pct=round(dd_10, 2),
        latest_zscore=round(latest_z, 2),
        bollinger_pct_b=round(pct_b, 3),
        anomalies=anomalies,
        data_source=data_source,
    )


def identify_and_register_new_scenario(
    ticker: str = "KRX:005930",
    source: str = "auto",
    discovered_path: Path | None = None,
) -> tuple[RegimeSnapshot, ScenarioSpec | None, bool]:
    """Scan M01 data for new market movements and register a new scenario if found."""
    bars, data_source = fetch_m01_market_series(ticker=ticker, source=source, min_bars=90)
    snapshot = analyze_market_regime(bars, ticker=ticker, data_source=data_source)

    if not snapshot.anomalies:
        return snapshot, None, False

    primary_anomaly = snapshot.anomalies[0]
    date_tag = snapshot.as_of_date.replace("-", "")
    sid = f"DISC_{primary_anomaly}_{date_tag}"
    spec = ScenarioSpec(
        scenario_id=sid,
        name=f"Discovered {primary_anomaly} ({snapshot.as_of_date})",
        category="DISCOVERED",
        regime=snapshot.regime,
        description=(
            f"Auto-identified from {ticker} ({data_source}): "
            f"anomalies={snapshot.anomalies}, 20d_vol={snapshot.annualized_vol_20d}%, "
            f"10d_dd={snapshot.drawdown_10d_pct}%"
        ),
        ticker=ticker,
        data_source=data_source,
        bars=list(bars[-90:]),
        metadata={
            "anomalies": snapshot.anomalies,
            "latest_zscore": snapshot.latest_zscore,
            "bollinger_pct_b": snapshot.bollinger_pct_b,
        },
    )
    newly_saved = save_discovered_scenario(spec, path=discovered_path)
    return snapshot, spec, newly_saved


def record_trial_run(as_of_date: str | None = None, state_path: Path | None = None) -> None:
    """Persist the latest trial execution date."""
    target = state_path or TRIAL_STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    today = as_of_date or dt.date.today().isoformat()
    payload = {"last_trial_date": today, "rolling_trial_days": ROLLING_TRIAL_DAYS}
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def calculate_trial_cadence(
    m03_changed: bool = False,
    regime_anomaly_detected: bool = False,
    today: dt.date | None = None,
    state_path: Path | None = None,
) -> TrialSchedule:
    """Compute periodic trial schedule and evaluate whether a trial should run now."""
    now = today or dt.date.today()
    target = state_path or TRIAL_STATE_PATH
    last_date_str: str | None = None
    days_since: int | None = None

    if target.exists():
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            last_date_str = data.get("last_trial_date")
            if last_date_str:
                last_dt = dt.date.fromisoformat(last_date_str)
                days_since = (now - last_dt).days
        except Exception:
            last_date_str = None

    if last_date_str is None:
        next_due = now
        trial_due = True
    else:
        next_due = dt.date.fromisoformat(last_date_str) + dt.timedelta(days=ROLLING_TRIAL_DAYS)
        trial_due = now >= next_due

    reasons: list[str] = []
    if trial_due:
        reasons.append(f"Periodic {ROLLING_TRIAL_DAYS}-day rolling trial is due.")
    if m03_changed:
        reasons.append("M03_Strategy definition changed.")
    if regime_anomaly_detected:
        reasons.append("New market regime anomaly detected.")

    return TrialSchedule(
        rolling_trial_days=ROLLING_TRIAL_DAYS,
        walk_forward_days=WALK_FORWARD_DAYS,
        rationale=(
            "14-day rolling cadence (= half of 20-trading-day volatility estimation window) "
            "captures regime shifts promptly while avoiding daily multiple-testing overfitting; "
            "90-day cadence performs full quarterly walk-forward recalibration."
        ),
        last_trial_date=last_date_str,
        next_trial_due_date=next_due.isoformat(),
        days_since_last=days_since,
        trial_due=trial_due,
        m03_changed=m03_changed,
        regime_anomaly_detected=regime_anomaly_detected,
        should_run_now=bool(reasons),
        reasons=reasons,
    )
