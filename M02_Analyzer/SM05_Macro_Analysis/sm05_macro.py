"""SM05_Macro_Analysis: Macro Regime, Yield Curve & FX Tactical Analyzer.

Consumes M01_Scraper macro_snapshot (Frankfurter FX, Yahoo rates/DXY, FRED, ECOS)
and produces regime classification, real rate, yield curve slope, and FX percentile.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

M01_ROOT = Path(__file__).resolve().parent.parent.parent / "M01_Scraper"
M02_ROOT = Path(__file__).resolve().parent.parent
for _p in (M01_ROOT, M02_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from reports.report_manager import save_analysis_report  # noqa: E402
from scrapers.common import save_output  # noqa: E402
from scrapers.macro_snapshot import fetch_macro_snapshot  # noqa: E402


def analyze_macro_regime(fx_days: int = 365) -> dict[str, Any]:
    """Analyze growth/inflation regime, yield curve, and USD/KRW FX percentile."""
    snap = fetch_macro_snapshot(fx_days=fx_days)
    fred = snap.get("fred", {})

    # Growth trend: INDPRO 12M comparison if available
    indpro = fred.get("INDPRO", [])
    growth_trend = "UP"
    if len(indpro) >= 13:
        growth_trend = "UP" if indpro[0] >= indpro[12] else "DOWN"
    elif len(indpro) >= 2:
        growth_trend = "UP" if indpro[0] >= indpro[1] else "DOWN"

    # Inflation trend: CPIAUCSL 12M acceleration check if available
    cpi = fred.get("CPIAUCSL", [])
    inflation_trend = "DOWN"
    if len(cpi) >= 14 and cpi[12] > 0 and cpi[13] > 0:
        yoy_now = (cpi[0] / cpi[12]) - 1.0
        yoy_prev = (cpi[1] / cpi[13]) - 1.0
        inflation_trend = "UP" if yoy_now > yoy_prev else "DOWN"

    us_10y = snap.get("us_10y_pct")
    us_3m = snap.get("us_3m_pct")
    dfii10 = fred.get("DFII10", [])
    real_rate_pct = dfii10[0] if dfii10 else (round(us_10y - 2.5, 2) if us_10y is not None else 1.2)

    t10y2y = fred.get("T10Y2Y", [])
    if t10y2y:
        yc_bps = round(t10y2y[0] * 100.0, 1)
    elif us_10y is not None and us_3m is not None:
        yc_bps = round((us_10y - us_3m) * 100.0, 1)
    else:
        yc_bps = 20.0

    fx_series = snap.get("usd_krw_series", [])
    latest_fx = snap.get("usd_krw_latest") or 1400.0
    if len(fx_series) >= 2:
        below = sum(1 for v in fx_series if v <= latest_fx)
        fx_percentile = round((below / len(fx_series)) * 100.0, 1)
    else:
        fx_percentile = 50.0

    kr_rate = snap.get("kr_base_rate_pct")
    kr_us_spread_bps = round((kr_rate - us_3m) * 100.0, 1) if (kr_rate is not None and us_3m is not None) else -150.0

    return {
        "module": "SM05_Macro_Analysis",
        "as_of": snap.get("as_of"),
        "macro_regime": {
            "growth_trend": growth_trend,
            "inflation_trend": inflation_trend,
            "real_rate_pct": round(real_rate_pct, 2),
            "yield_curve_10y_2y_bps": yc_bps,
        },
        "fx_tactical": {
            "usd_krw": round(latest_fx, 2),
            "usd_krw_percentile": fx_percentile,
            "kr_us_rate_spread_bps": kr_us_spread_bps,
            "dxy": round(snap["dxy"], 2) if snap.get("dxy") is not None else 105.0,
        },
    }


def _write_sm05_report(res: dict[str, Any], fx_days: int) -> Path:
    mr = res["macro_regime"]
    fx = res["fx_tactical"]
    g, inf = mr["growth_trend"], mr["inflation_trend"]
    yc = mr["yield_curve_10y_2y_bps"]

    if g == "UP" and inf == "DOWN":
        regime_label = "GOLDILOCKS (성장 확장 · 물가 안정 — 위험자산 우호)"
    elif g == "UP" and inf == "UP":
        regime_label = "REFLATION / OVERHEAT (경기 확장 · 인플레 재가속 — 원자재·가치주 우호)"
    elif g == "DOWN" and inf == "UP":
        regime_label = "STAGFLATION CAUTION (성장 둔화 · 물가 부담 — 방어적 포지션)"
    else:
        regime_label = "DISINFLATIONARY SLOWDOWN (성장 둔화 · 물가 하락 — 장기채·우량성장주 선별)"

    bottom_line = (
        f"성장 추세 {g}, 물가 추세 {inf}, 실질금리 {mr['real_rate_pct']}%, 장단기 금리차(10Y-2Y) {yc}bps이며 "
        f"원/달러 환율은 {fx['usd_krw']}원({fx_days}일 백분위 {fx['usd_krw_percentile']}%) 수준입니다."
    )
    tear_sheet = {
        "성장 추세 (INDPRO)": g,
        "인플레이션 추세 (CPI YoY)": inf,
        "실질금리 (Real Rate)": f"{mr['real_rate_pct']}%",
        "장단기 금리차 (10Y-2Y)": f"{yc} bps",
        "원/달러 환율 (백분위)": f"{fx['usd_krw']} KRW ({fx['usd_krw_percentile']}%)",
        "한미 금리차": f"{fx['kr_us_rate_spread_bps']} bps",
        "달러 인덱스 (DXY)": str(fx["dxy"]),
    }
    pillars = [
        f"거시 국면 판별: 성장({g}) × 인플레({inf}) 조합에 따른 자산배분 방향성 도출.",
        f"유동성/금리 신호: 10Y-2Y 스프레드 {yc}bps 및 실질금리 {mr['real_rate_pct']}% 수준 점검.",
        f"외환 전술 포지셔닝: USD/KRW {fx['usd_krw']} ({fx_days}일 내 {fx['usd_krw_percentile']}% 분위) 기반 수출주/내수주 민감도 반영.",
    ]
    risks = [
        f"한미 금리차({fx['kr_us_rate_spread_bps']}bps) 역전 지속 시 원화 변동성 확대 리스크.",
        "장단기 금리차 역전/재역전(Bear Steepening) 구간의 경기 침체 후행 충격 가능성.",
    ]
    return save_analysis_report(
        module="SM05_Macro_Analysis",
        target=f"Global & KR Macro Regime ({fx_days}D)",
        techniques=[
            "Growth × Inflation 4-Regime Classification",
            "Yield Curve (10Y-2Y) & Real Rate Check",
            "USD/KRW Percentile & Rate Spread Tactical Signal",
        ],
        sources=[
            "M01_Scraper: macro_snapshot.py (FRED INDPRO/CPIAUCSL/DFII10/T10Y2Y, Frankfurter FX, Yahoo Rates/DXY, ECOS)"
        ],
        rating=regime_label,
        bottom_line=bottom_line,
        tear_sheet=tear_sheet,
        investment_pillars=pillars,
        risk_factors=risks,
        reference_summary=[
            f"기준일: {res.get('as_of')}",
            f"USD/KRW: {fx['usd_krw']}원 (백분위 {fx['usd_krw_percentile']}%), DXY: {fx['dxy']}",
        ],
        rationale=[
            f"INDPRO 기반 성장 추세({g})와 CPI YoY 가속도({inf})를 결합해 거시 레짐을 분류했습니다.",
            f"실질금리({mr['real_rate_pct']}%) 및 환율 백분위({fx['usd_krw_percentile']}%)로 밸류에이션 할인율·수출 채산성 압력을 점검했습니다.",
        ],
        chain_of_thought=[
            "[거시 데이터 수집] M01_Scraper macro_snapshot으로 FRED·ECOS·환율·금리 시계열을 수집했습니다.",
            f"[레짐 분류] 성장({g})과 물가({inf})의 방향성을 교차해 '{regime_label}' 국면으로 판별했습니다.",
            f"[금리/환율 검증] 10Y-2Y({yc}bps)와 원/달러 백분위({fx['usd_krw_percentile']}%)로 전술적 리스크를 점검했습니다.",
        ],
        raw_payload=res,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="SM05 Macro Analysis CLI (powered by M01_Scraper)")
    parser.add_argument("--fx-days", type=int, default=365)
    parser.add_argument("--no-report", action="store_true", help="Skip saving markdown report to reports/")
    parser.add_argument("--out", help="Optional output file path (.json)")
    args = parser.parse_args()
    res = analyze_macro_regime(fx_days=args.fx_days)
    if not args.no_report:
        rpath = _write_sm05_report(res, fx_days=args.fx_days)
        res["report_path"] = str(rpath)
    save_output(res, args.out)


if __name__ == "__main__":
    main()
