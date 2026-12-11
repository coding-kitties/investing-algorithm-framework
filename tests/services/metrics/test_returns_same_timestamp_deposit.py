"""Return metrics when a deposit shares the timestamp of the first snapshot.

A vector backtest writes its initial snapshot at ``start_date`` and then one
snapshot per bar. With ``ScheduledDeposit(fire_on_anchor=True)`` the first
bar's snapshot has the same timestamp as the initial one and carries the
deposit as ``cash_flow``.
"""
from datetime import datetime, timedelta, timezone
from unittest import TestCase

from investing_algorithm_framework.domain import PortfolioSnapshot
from investing_algorithm_framework.services.metrics import (
    get_annual_volatility, get_monthly_returns, get_yearly_returns,
)
from investing_algorithm_framework.services.metrics._returns_helper import (
    daily_twr_returns, snapshots_to_dataframe,
)

START = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _snapshot(day, total_value, cash_flow=0.0):
    return PortfolioSnapshot(
        total_value=total_value,
        cash_flow=cash_flow,
        created_at=START + timedelta(days=day),
    )


def _flat_portfolio_with_anchor_deposit():
    # 1000 to start with, 500 deposited at the start, nothing ever traded.
    snapshots = [_snapshot(0, 1000.0), _snapshot(0, 1500.0, cash_flow=500.0)]
    snapshots += [_snapshot(day, 1500.0) for day in range(1, 60)]
    return snapshots


class TestReturnsWithSameTimestampDeposit(TestCase):

    def test_same_timestamp_rows_keep_last_value_and_all_cash_flow(self):
        snapshots = [
            _snapshot(0, 1000.0),
            _snapshot(1, 1000.0),
            _snapshot(1, 1200.0, cash_flow=200.0),
            _snapshot(2, 1200.0),
        ]
        df = snapshots_to_dataframe(snapshots)
        self.assertEqual([1000.0, 1200.0, 1200.0], list(df["total_value"]))
        self.assertEqual([0.0, 200.0, 0.0], list(df["cash_flow"]))

    def test_monthly_returns_are_zero_for_flat_portfolio(self):
        returns = get_monthly_returns(_flat_portfolio_with_anchor_deposit())
        self.assertEqual(2, len(returns))
        for value, _ in returns:
            self.assertAlmostEqual(0.0, value)

    def test_yearly_returns_are_zero_for_flat_portfolio(self):
        returns = get_yearly_returns(_flat_portfolio_with_anchor_deposit())
        self.assertEqual(1, len(returns))
        self.assertAlmostEqual(0.0, returns[0][0])

    def test_daily_returns_are_zero_for_flat_portfolio(self):
        returns = daily_twr_returns(_flat_portfolio_with_anchor_deposit())
        self.assertEqual(59, len(returns))
        self.assertAlmostEqual(0.0, float(returns.abs().max()))

    def test_volatility_is_zero_for_flat_portfolio(self):
        self.assertAlmostEqual(
            0.0,
            get_annual_volatility(_flat_portfolio_with_anchor_deposit()),
        )
