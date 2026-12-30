"""South Korean 2026 tax law & brokerage fee calculator (baseline earned income: 100M KRW)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import DEFAULT_EARNED_INCOME_KRW

# 2026 Korean Securities Transaction Tax & Fee Defaults
KR_BROKERAGE_FEE_RATE = 0.00015  # 0.015%
US_BROKERAGE_FEE_RATE = 0.0007   # 0.07% (negotiated/online)
US_FX_SPREAD_RATE = 0.001        # 0.10% FX spread

KR_SECURITIES_TX_TAX: dict[str, float] = {
    "KOSPI": 0.0020,       # 0.05% + 농특세 0.15%
    "KOSDAQ": 0.0020,      # 0.20%
    "KONEX": 0.0020,       # 0.10% + 농특세 0.10%
    "KR_ETF_EQUITY": 0.0,  # 비과세
    "KR_ETF_OVERSEAS": 0.0,# 거래세 비과세 (매매차익 배당소득세 15.4%)
    "US_STOCK": 0.0,       # SEC/TAF 미미, 양도세 별도
    "US_ETF": 0.0,
}

DIVIDEND_WITHHOLDING_RATE = 0.154  # 14% 소득세 + 1.4% 지방소득세
US_CAPITAL_GAINS_DEDUCTION_KRW = 2_500_000
US_CAPITAL_GAINS_TAX_RATE = 0.22   # 20% + 2% 지방소득세
FINANCIAL_INCOME_COMPREHENSIVE_THRESHOLD_KRW = 20_000_000


def estimate_earned_income_tax_base(earned_income_krw: float = DEFAULT_EARNED_INCOME_KRW) -> float:
    """Estimate Korean taxable income base (과세표준) from gross earned income (근로소득)."""
    if earned_income_krw <= 5_000_000:
        deduction = earned_income_krw * 0.70
    elif earned_income_krw <= 15_000_000:
        deduction = 3_500_000 + (earned_income_krw - 5_000_000) * 0.40
    elif earned_income_krw <= 45_000_000:
        deduction = 7_500_000 + (earned_income_krw - 15_000_000) * 0.15
    elif earned_income_krw <= 100_000_000:
        deduction = 12_000_000 + (earned_income_krw - 45_000_000) * 0.05
    else:
        deduction = min(20_000_000, 14_750_000 + (earned_income_krw - 100_000_000) * 0.02)

    # Conservative standard personal + social insurance deductions (~8.25M KRW at 100M salary)
    standard_extra_deduction = 8_250_000
    return max(0.0, earned_income_krw - deduction - standard_extra_deduction)


def korean_progressive_marginal_rate(tax_base_krw: float) -> float:
    """Return Korean comprehensive income tax marginal rate including 10% local income tax."""
    if tax_base_krw <= 14_000_000:
        return 0.066
    if tax_base_krw <= 50_000_000:
        return 0.165
    if tax_base_krw <= 88_000_000:
        return 0.264
    if tax_base_krw <= 150_000_000:
        return 0.385
    if tax_base_krw <= 300_000_000:
        return 0.418
    if tax_base_krw <= 500_000_000:
        return 0.440
    if tax_base_krw <= 1_000_000_000:
        return 0.462
    return 0.495


@dataclass
class TradeCostResult:
    brokerage_fee_krw: float
    transaction_tax_krw: float
    fx_cost_krw: float
    total_cost_krw: float


def calculate_trade_cost(
    side: str,
    market: str,
    notional_krw: float,
) -> TradeCostResult:
    """Calculate brokerage fee, securities transaction tax, and FX spread for a single order."""
    market_upper = market.upper()
    is_us = market_upper.startswith("US")
    fee_rate = US_BROKERAGE_FEE_RATE if is_us else KR_BROKERAGE_FEE_RATE
    brokerage_fee = round(notional_krw * fee_rate, 2)
    fx_cost = round(notional_krw * US_FX_SPREAD_RATE, 2) if is_us else 0.0

    tx_tax = 0.0
    if side.upper() == "SELL":
        tx_rate = KR_SECURITIES_TX_TAX.get(market_upper, 0.0020 if not is_us else 0.0)
        tx_tax = round(notional_krw * tx_rate, 2)

    return TradeCostResult(
        brokerage_fee_krw=brokerage_fee,
        transaction_tax_krw=tx_tax,
        fx_cost_krw=fx_cost,
        total_cost_krw=round(brokerage_fee + tx_tax + fx_cost, 2),
    )


def calculate_monthly_tax_summary(
    *,
    kr_equity_realized_pnl_krw: float = 0.0,
    kr_etf_overseas_realized_pnl_krw: float = 0.0,
    us_realized_pnl_krw: float = 0.0,
    ytd_us_realized_pnl_before_krw: float = 0.0,
    dividend_income_krw: float = 0.0,
    ytd_financial_income_before_krw: float = 0.0,
    earned_income_krw: float = DEFAULT_EARNED_INCOME_KRW,
    is_major_shareholder: bool = False,
) -> dict[str, Any]:
    """Compute Korean income/capital-gains tax accrual for the month given 100M KRW salary."""
    # 1. Domestic equity capital gains (retail exempt unless major shareholder >= 5B KRW)
    kr_cap_gains_tax = 0.0
    if is_major_shareholder and kr_equity_realized_pnl_krw > 0:
        kr_cap_gains_tax = kr_equity_realized_pnl_krw * 0.22

    # 2. Overseas equity capital gains (2.5M KRW annual deduction, 22% separate taxation)
    ytd_us_after = ytd_us_realized_pnl_before_krw + us_realized_pnl_krw
    taxable_before = max(0.0, ytd_us_realized_pnl_before_krw - US_CAPITAL_GAINS_DEDUCTION_KRW)
    taxable_after = max(0.0, ytd_us_after - US_CAPITAL_GAINS_DEDUCTION_KRW)
    us_cap_gains_tax = max(0.0, (taxable_after - taxable_before) * US_CAPITAL_GAINS_TAX_RATE)

    # 3. Financial income (dividends + KR-listed overseas/derivative ETF gains)
    monthly_fin_income = max(0.0, dividend_income_krw) + max(0.0, kr_etf_overseas_realized_pnl_krw)
    withholding_tax = monthly_fin_income * DIVIDEND_WITHHOLDING_RATE

    # Comprehensive financial income tax (> 20M KRW/year combined with 100M KRW earned income)
    ytd_fin_after = ytd_financial_income_before_krw + monthly_fin_income
    excess_before = max(0.0, ytd_financial_income_before_krw - FINANCIAL_INCOME_COMPREHENSIVE_THRESHOLD_KRW)
    excess_after = max(0.0, ytd_fin_after - FINANCIAL_INCOME_COMPREHENSIVE_THRESHOLD_KRW)
    new_excess = max(0.0, excess_after - excess_before)

    earned_tax_base = estimate_earned_income_tax_base(earned_income_krw)
    marginal_rate = korean_progressive_marginal_rate(earned_tax_base + excess_after)
    comprehensive_surtax = 0.0
    if new_excess > 0 and marginal_rate > DIVIDEND_WITHHOLDING_RATE:
        comprehensive_surtax = new_excess * (marginal_rate - DIVIDEND_WITHHOLDING_RATE)

    total_income_tax = round(kr_cap_gains_tax + us_cap_gains_tax + withholding_tax + comprehensive_surtax, 2)
    return {
        "earned_income_krw": earned_income_krw,
        "estimated_earned_tax_base_krw": round(earned_tax_base, 2),
        "marginal_rate_with_local_pct": round(marginal_rate * 100, 2),
        "kr_capital_gains_tax_krw": round(kr_cap_gains_tax, 2),
        "us_capital_gains_tax_krw": round(us_cap_gains_tax, 2),
        "financial_withholding_tax_krw": round(withholding_tax, 2),
        "comprehensive_financial_surtax_krw": round(comprehensive_surtax, 2),
        "total_income_tax_krw": total_income_tax,
    }
