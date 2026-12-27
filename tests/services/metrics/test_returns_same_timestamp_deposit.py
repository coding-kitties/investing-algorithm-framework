"""Return metrics when a deposit shares the timestamp of the first snapshot.

A vector backtest writes its initial snapshot at ``start_date`` and then one
snapshot per bar. With ``ScheduledDeposit(fire_on_anchor=True)`` the first
bar's snapshot has the same timestamp as the initial one and carries the
deposit as ``cash_flow``. Fees or gains from a trade opened on that first bar
land in the same snapshot and must still count as return.
"""
from datetime import datetime, timedelta, timezone
from unittest import TestCase

import numpy as np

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

    def test_initial_snapshot_is_kept_as_the_baseline(self):
        snapshots = [
            _snapshot(0, 1000.0),
            _snapshot(0, 1200.0, cash_flow=500.0),
            _snapshot(0, 1490.0),
            _snapshot(1, 1490.0),
        ]
        df = snapshots_to_dataframe(snapshots)
        self.assertEqual([1000.0, 1490.0, 1490.0], list(df["total_value"]))
        self.assertEqual([0.0, 500.0, 0.0], list(df["cash_flow"]))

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
        self.assertEqual(60, len(returns))
        self.assertAlmostEqual(0.0, float(returns.abs().max()))

    def test_volatility_is_zero_for_flat_portfolio(self):
        self.assertAlmostEqual(
            0.0,
            get_annual_volatility(_flat_portfolio_with_anchor_deposit()),
        )


def _first_bar(value, cash_flow=0.0):
    # 1000 to start with; the first bar, at the same timestamp, ends at
    # ``value`` with ``cash_flow`` deposited; flat afterwards.
    snapshots = [_snapshot(0, 1000.0), _snapshot(0, value, cash_flow)]
    snapshots += [_snapshot(day, value) for day in range(1, 60)]
    return snapshots


# (first-bar value, first-bar deposit, expected first-period return)
FIRST_BAR_CASES = [
    (990.0, 0.0, -0.01),     # opening fee, no deposit
    (1010.0, 0.0, 0.01),     # first-bar gain, no deposit
    (1490.0, 500.0, -0.01),  # opening fee with an anchor deposit
    (1510.0, 500.0, 0.01),   # first-bar gain with an anchor deposit
]


class TestReturnsWithFirstBarActivity(TestCase):

    def test_monthly_returns_keep_first_bar_activity(self):
        for value, deposit, expected in FIRST_BAR_CASES:
            with self.subTest(value=value, deposit=deposit):
                returns = get_monthly_returns(_first_bar(value, deposit))
                self.assertEqual(2, len(returns))
                self.assertAlmostEqual(expected, returns[0][0])
                self.assertAlmostEqual(0.0, returns[1][0])

    def test_yearly_returns_keep_first_bar_activity(self):
        for value, deposit, expected in FIRST_BAR_CASES:
            with self.subTest(value=value, deposit=deposit):
                returns = get_yearly_returns(_first_bar(value, deposit))
                self.assertEqual(1, len(returns))
                self.assertAlmostEqual(expected, returns[0][0])

    def test_daily_returns_keep_first_bar_activity(self):
        for value, deposit, expected in FIRST_BAR_CASES:
            with self.subTest(value=value, deposit=deposit):
                returns = daily_twr_returns(_first_bar(value, deposit))
                self.assertEqual(60, len(returns))
                self.assertAlmostEqual(expected, float(returns.iloc[0]))
                self.assertAlmostEqual(
                    0.0, float(returns.iloc[1:].abs().max())
                )

    def test_volatility_keeps_first_bar_activity(self):
        for value, deposit, expected in FIRST_BAR_CASES:
            with self.subTest(value=value, deposit=deposit):
                log_returns = [np.log(1 + expected)] + [0.0] * 59
                self.assertAlmostEqual(
                    np.std(log_returns, ddof=1) * np.sqrt(365),
                    get_annual_volatility(_first_bar(value, deposit)),
                )

    def test_single_initial_snapshot_per_day_is_unchanged(self):
        snapshots = [_snapshot(day, 1000.0 + day) for day in range(3)]
        returns = daily_twr_returns(snapshots)
        self.assertEqual(2, len(returns))
        self.assertAlmostEqual(1001.0 / 1000.0 - 1, float(returns.iloc[0]))
