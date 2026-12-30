"""Paper Trading Environment with realistic execution, costs, and risk controls."""

from __future__ import annotations

from typing import Callable

from .metrics import compute_performance_metrics
from .models import BacktestResult, ExecutionConfig, Fill, MarketBar, Order, Position, ScenarioSpec


class PaperTradingEnvironment:
    """Point-in-time paper trading simulator preventing look-ahead bias."""

    def __init__(self, config: ExecutionConfig | None = None) -> None:
        self.config = config or ExecutionConfig()
        self.cash: float = self.config.initial_cash
        self.positions: dict[str, Position] = {}
        self.fills: list[Fill] = []
        self.equity_curve: list[float] = []
        self.peak_nav: float = self.config.initial_cash
        self.circuit_breaker_triggered: bool = False
        self.rejected_or_partial_orders: int = 0
        self.total_traded_value: float = 0.0
        self.total_cost_paid: float = 0.0

    def reset(self) -> None:
        self.cash = self.config.initial_cash
        self.positions.clear()
        self.fills.clear()
        self.equity_curve.clear()
        self.peak_nav = self.config.initial_cash
        self.circuit_breaker_triggered = False
        self.rejected_or_partial_orders = 0
        self.total_traded_value = 0.0
        self.total_cost_paid = 0.0

    def nav(self, prices: dict[str, float]) -> float:
        pos_val = sum(pos.market_value(prices.get(t, pos.avg_cost)) for t, pos in self.positions.items())
        return self.cash + pos_val

    def _compute_slippage_bps(self, order_value: float, adtv: float) -> float:
        if adtv <= 0:
            return self.config.base_slippage_bps + self.config.impact_coeff_bps
        participation = min(1.0, order_value / adtv)
        return self.config.base_slippage_bps + (self.config.impact_coeff_bps * participation)

    def execute_order(self, order: Order, exec_bar: MarketBar) -> Fill | None:
        """Execute a queued order at bar t+1 open with liquidity cap & slippage."""
        raw_price = exec_bar.open if exec_bar.open > 0 else exec_bar.close
        if raw_price <= 0:
            self.rejected_or_partial_orders += 1
            return None

        current_nav = self.nav({order.ticker: raw_price})
        if current_nav <= 0:
            self.rejected_or_partial_orders += 1
            return None

        # MDD circuit breaker exposure scaling
        drawdown = (current_nav / self.peak_nav) - 1.0 if self.peak_nav > 0 else 0.0
        exposure_scale = 1.0
        if drawdown <= self.config.mdd_limit_pct:
            self.circuit_breaker_triggered = True
            exposure_scale = 0.25

        capped_weight = min(max(0.0, order.target_weight), self.config.max_position_weight) * exposure_scale
        target_value = current_nav * capped_weight

        pos = self.positions.get(order.ticker, Position(ticker=order.ticker))
        current_value = pos.shares * raw_price
        delta_value = target_value - current_value

        if abs(delta_value) < current_nav * 0.01:
            return None

        side = "BUY" if delta_value > 0 else "SELL"
        desired_value = abs(delta_value)

        # Liquidity cap: max 5% of ADTV per bar
        max_liq_value = max(0.0, exec_bar.adtv * self.config.max_adtv_pct)
        partial = False
        if max_liq_value > 0 and desired_value > max_liq_value:
            desired_value = max_liq_value
            partial = True
            self.rejected_or_partial_orders += 1

        slip_bps = self._compute_slippage_bps(desired_value, exec_bar.adtv)
        slip_frac = slip_bps / 10_000.0
        fill_price = raw_price * (1.0 + slip_frac) if side == "BUY" else raw_price * (1.0 - slip_frac)
        if fill_price <= 0:
            self.rejected_or_partial_orders += 1
            return None

        if side == "BUY":
            max_affordable = self.cash / (1.0 + (self.config.fee_bps / 10_000.0))
            trade_val = min(desired_value, max_affordable)
            shares = int(trade_val // fill_price)
            if shares <= 0:
                self.rejected_or_partial_orders += 1
                return None
            gross_val = shares * fill_price
            fee = gross_val * (self.config.fee_bps / 10_000.0)
            tax = 0.0
            slip_cost = shares * (fill_price - raw_price)
            total_cost = fee + tax + slip_cost
            self.cash -= gross_val + fee

            new_shares = pos.shares + shares
            pos.avg_cost = ((pos.shares * pos.avg_cost) + gross_val) / new_shares
            pos.shares = new_shares
            self.positions[order.ticker] = pos
        else:
            shares = min(pos.shares, int(desired_value // fill_price))
            if shares <= 0:
                return None
            gross_val = shares * fill_price
            fee = gross_val * (self.config.fee_bps / 10_000.0)
            tax = gross_val * (self.config.sell_tax_bps / 10_000.0)
            slip_cost = shares * (raw_price - fill_price)
            total_cost = fee + tax + slip_cost
            self.cash += gross_val - fee - tax

            pos.realized_pnl += (fill_price - pos.avg_cost) * shares - fee - tax
            pos.shares -= shares
            if pos.shares == 0:
                pos.avg_cost = 0.0
            self.positions[order.ticker] = pos

        self.total_traded_value += gross_val
        self.total_cost_paid += total_cost
        fill = Fill(
            date=exec_bar.date,
            ticker=order.ticker,
            side=side,
            shares=shares,
            raw_price=round(raw_price, 4),
            fill_price=round(fill_price, 4),
            gross_value=round(gross_val, 2),
            fee=round(fee, 2),
            tax=round(tax, 2),
            slippage_cost=round(slip_cost, 2),
            total_cost=round(total_cost, 2),
            partial=partial,
            reason=order.reason,
        )
        self.fills.append(fill)
        return fill

    def run_backtest(
        self,
        strategy_id: str,
        scenario: ScenarioSpec,
        signal_fn: Callable[[list[MarketBar], dict[str, float]], float],
        params: dict[str, float] | None = None,
    ) -> BacktestResult:
        """Run a point-in-time paper trading simulation over a ScenarioSpec."""
        self.reset()
        bars = scenario.bars
        if len(bars) < 2:
            raise ValueError(f"Scenario {scenario.scenario_id} requires at least 2 bars.")

        pending_order: Order | None = None
        ticker = scenario.ticker
        p = params or {}

        for idx, bar in enumerate(bars):
            if pending_order is not None:
                self.execute_order(pending_order, bar)
                pending_order = None

            cur_nav = self.nav({ticker: bar.close})
            if cur_nav > self.peak_nav:
                self.peak_nav = cur_nav
            self.equity_curve.append(round(cur_nav, 2))

            if idx < len(bars) - 1:
                history = bars[: idx + 1]
                target_weight = signal_fn(history, p)
                cur_pos = self.positions.get(ticker)
                cur_weight = ((cur_pos.shares * bar.close) / cur_nav) if (cur_pos and cur_nav > 0) else 0.0
                if abs(target_weight - cur_weight) >= 0.05:
                    side = "BUY" if target_weight > cur_weight else "SELL"
                    pending_order = Order(
                        ticker=ticker,
                        side=side,
                        target_weight=target_weight,
                        signal_date=bar.date,
                        reason=f"{strategy_id} signal",
                    )

        metrics = compute_performance_metrics(
            equity_curve=self.equity_curve,
            fills=self.fills,
            total_traded_value=self.total_traded_value,
            total_cost_paid=self.total_cost_paid,
            rejected_or_partial_orders=self.rejected_or_partial_orders,
            risk_free_rate_annual=self.config.risk_free_rate_annual,
        )

        return BacktestResult(
            strategy_id=strategy_id,
            scenario_id=scenario.scenario_id,
            scenario_category=scenario.category,
            regime=scenario.regime,
            data_source=scenario.data_source,
            metrics=metrics,
            equity_curve=self.equity_curve,
            final_nav=self.equity_curve[-1],
            circuit_breaker_triggered=self.circuit_breaker_triggered,
            params_used=dict(p),
        )
