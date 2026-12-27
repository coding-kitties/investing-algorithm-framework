"""
Tests for generate_backtest_summary_metrics function.

Tests cover:
- safe_weighted_mean helper function
- _compound_percentage_returns helper function
- generate_backtest_summary_metrics main function
- Aggregation logic verification for different metric types
"""

import json
import math
import os
import unittest
from decimal import Decimal
from glob import glob
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np

from investing_algorithm_framework.domain import (
    BacktestIndexRow, BacktestMetrics,
)
from investing_algorithm_framework.domain.backtesting.backtest import (
    _regenerate_summary,
)

from investing_algorithm_framework.domain.backtesting.combine_backtests import (
    safe_weighted_mean,
    _compound_percentage_returns,
    generate_backtest_summary_metrics,
)


def create_mock_backtest_metrics(
    total_net_gain=100.0,
    total_net_gain_percentage=0.10,
    total_loss=50.0,
    gross_loss=50.0,
    total_loss_percentage=0.05,
    total_growth=100.0,
    total_growth_percentage=0.10,
    gross_profit=150.0,
    initial_unallocated=1000.0,
    cagr=0.12,
    sharpe_ratio=1.5,
    sortino_ratio=2.0,
    calmar_ratio=1.2,
    profit_factor=2.0,
    annual_volatility=0.15,
    max_drawdown=0.10,
    max_drawdown_duration=30,
    trades_per_year=50,
    win_rate=0.6,
    current_win_rate=0.55,
    win_loss_ratio=1.5,
    current_win_loss_ratio=1.4,
    number_of_trades=10,
    number_of_trades_closed=8,
    cumulative_exposure=0.8,
    exposure_ratio=0.75,
    average_trade_return=12.5,
    average_trade_return_percentage=1.25,
    average_trade_loss=-25.0,
    average_trade_loss_percentage=-2.5,
    average_trade_gain=50.0,
    average_trade_gain_percentage=5.0,
    total_number_of_days=365,
    var_95=0.02,
    cvar_95=0.03,
    average_trade_duration=24.0,
    average_win_duration=20.0,
    average_loss_duration=30.0,
    max_consecutive_wins=3,
    max_consecutive_losses=2,
):
    """Helper to create mock BacktestMetrics objects."""
    metrics = MagicMock()
    metrics.total_net_gain = total_net_gain
    metrics.total_net_gain_percentage = total_net_gain_percentage
    metrics.total_loss = total_loss
    metrics.gross_loss = gross_loss
    metrics.total_loss_percentage = total_loss_percentage
    metrics.total_growth = total_growth
    metrics.total_growth_percentage = total_growth_percentage
    metrics.gross_profit = gross_profit
    metrics.initial_unallocated = initial_unallocated
    metrics.cagr = cagr
    metrics.sharpe_ratio = sharpe_ratio
    metrics.sortino_ratio = sortino_ratio
    metrics.calmar_ratio = calmar_ratio
    metrics.profit_factor = profit_factor
    metrics.annual_volatility = annual_volatility
    metrics.max_drawdown = max_drawdown
    metrics.max_drawdown_duration = max_drawdown_duration
    metrics.trades_per_year = trades_per_year
    metrics.win_rate = win_rate
    metrics.current_win_rate = current_win_rate
    metrics.win_loss_ratio = win_loss_ratio
    metrics.current_win_loss_ratio = current_win_loss_ratio
    metrics.number_of_trades = number_of_trades
    metrics.number_of_trades_closed = number_of_trades_closed
    # These fixtures have no breakeven trades.
    metrics.number_of_positive_trades = number_of_trades_closed * win_rate
    metrics.number_of_negative_trades = (
        number_of_trades_closed - metrics.number_of_positive_trades
    )
    metrics.cumulative_exposure = cumulative_exposure
    metrics.exposure_ratio = exposure_ratio
    metrics.average_trade_return = average_trade_return
    metrics.average_trade_return_percentage = average_trade_return_percentage
    metrics.average_trade_loss = average_trade_loss
    metrics.average_trade_loss_percentage = average_trade_loss_percentage
    metrics.average_trade_gain = average_trade_gain
    metrics.average_trade_gain_percentage = average_trade_gain_percentage
    metrics.total_number_of_days = total_number_of_days
    metrics.var_95 = var_95
    metrics.cvar_95 = cvar_95
    metrics.average_trade_duration = average_trade_duration
    metrics.average_win_duration = average_win_duration
    metrics.average_loss_duration = average_loss_duration
    metrics.max_consecutive_wins = max_consecutive_wins
    metrics.max_consecutive_losses = max_consecutive_losses
    return metrics


class TestSafeWeightedMean(unittest.TestCase):
    """Tests for safe_weighted_mean helper function."""

    def test_basic_weighted_mean(self):
        """Test basic weighted mean calculation."""
        values = [10, 20, 30]
        weights = [1, 1, 1]

        result = safe_weighted_mean(values, weights)

        # Equal weights: (10 + 20 + 30) / 3 = 20
        self.assertEqual(result, 20.0)

    def test_unequal_weights(self):
        """Test weighted mean with unequal weights."""
        values = [10, 20]
        weights = [1, 3]

        result = safe_weighted_mean(values, weights)

        # (10*1 + 20*3) / (1+3) = 70 / 4 = 17.5
        self.assertEqual(result, 17.5)

    def test_ignores_none_values(self):
        """Test that None values are ignored."""
        values = [10, None, 30]
        weights = [1, 1, 1]

        result = safe_weighted_mean(values, weights)

        # Only 10 and 30: (10 + 30) / 2 = 20
        self.assertEqual(result, 20.0)

    def test_ignores_none_weights(self):
        """Test that None weights are ignored."""
        values = [10, 20, 30]
        weights = [1, None, 1]

        result = safe_weighted_mean(values, weights)

        # Only 10 and 30: (10 + 30) / 2 = 20
        self.assertEqual(result, 20.0)

    def test_ignores_zero_weights(self):
        """Test that zero weights are ignored."""
        values = [10, 20, 30]
        weights = [1, 0, 1]

        result = safe_weighted_mean(values, weights)

        # Zero weight ignored: (10 + 30) / 2 = 20
        self.assertEqual(result, 20.0)

    def test_ignores_negative_weights(self):
        """Test that negative weights are ignored."""
        values = [10, 20, 30]
        weights = [1, -1, 1]

        result = safe_weighted_mean(values, weights)

        # Negative weight ignored: (10 + 30) / 2 = 20
        self.assertEqual(result, 20.0)

    def test_empty_lists(self):
        """Test with empty lists."""
        result = safe_weighted_mean([], [])
        self.assertIsNone(result)

    def test_all_none_values(self):
        """Test when all values are None."""
        values = [None, None, None]
        weights = [1, 1, 1]

        result = safe_weighted_mean(values, weights)

        self.assertIsNone(result)

    def test_all_zero_weights(self):
        """Test when all weights are zero."""
        values = [10, 20, 30]
        weights = [0, 0, 0]

        result = safe_weighted_mean(values, weights)

        self.assertIsNone(result)

    def test_single_value(self):
        """Test with single value."""
        values = [42]
        weights = [1]

        result = safe_weighted_mean(values, weights)

        self.assertEqual(result, 42.0)


class TestCompoundPercentageReturns(unittest.TestCase):
    """Tests for _compound_percentage_returns helper function.

    The framework uses **decimal** percentages (e.g. ``0.10`` for 10%),
    so all inputs and outputs of this helper are decimals. See issue
    #511 (B5).
    """

    def test_basic_compounding(self):
        """Test basic percentage compounding."""
        # 10% followed by 5%
        # (1 + 0.10) * (1 + 0.05) - 1 = 1.155 - 1 = 0.155 = 15.5%
        percentages = [0.10, 0.05]

        result = _compound_percentage_returns(percentages)

        self.assertAlmostEqual(result, 0.155, places=5)

    def test_simple_compounding_not_addition(self):
        """Verify compounding is used, not simple addition."""
        # If using addition: 0.10 + 0.10 = 0.20
        # If using compounding: (1.1) * (1.1) - 1 = 0.21
        percentages = [0.10, 0.10]

        result = _compound_percentage_returns(percentages)

        # Should be 0.21, not 0.20
        self.assertAlmostEqual(result, 0.21, places=5)

    def test_negative_returns(self):
        """Test compounding with negative returns."""
        # -10% followed by -10%
        # (1 - 0.10) * (1 - 0.10) - 1 = 0.81 - 1 = -0.19
        percentages = [-0.10, -0.10]

        result = _compound_percentage_returns(percentages)

        self.assertAlmostEqual(result, -0.19, places=5)

    def test_mixed_positive_negative(self):
        """Test compounding with mixed positive and negative returns."""
        # +20% followed by -10%
        # (1 + 0.20) * (1 - 0.10) - 1 = 1.2 * 0.9 - 1 = 0.08
        percentages = [0.20, -0.10]

        result = _compound_percentage_returns(percentages)

        self.assertAlmostEqual(result, 0.08, places=5)

    def test_ignores_none(self):
        """Test that None values are ignored."""
        percentages = [0.10, None, 0.10]

        result = _compound_percentage_returns(percentages)

        # Only 0.10 and 0.10: 0.21
        self.assertAlmostEqual(result, 0.21, places=5)

    def test_empty_list(self):
        """Test with empty list."""
        result = _compound_percentage_returns([])
        self.assertIsNone(result)

    def test_all_none(self):
        """Test when all values are None."""
        percentages = [None, None, None]
        result = _compound_percentage_returns(percentages)
        self.assertIsNone(result)

    def test_single_return(self):
        """Test with single return."""
        percentages = [0.15]

        result = _compound_percentage_returns(percentages)

        self.assertAlmostEqual(result, 0.15, places=5)

    def test_zero_returns(self):
        """Test with zero returns."""
        # 0% doesn't change the total
        percentages = [0.10, 0, 0.05]

        result = _compound_percentage_returns(percentages)

        # (1.1) * (1.0) * (1.05) - 1 = 0.155
        self.assertAlmostEqual(result, 0.155, places=5)

    def test_large_loss_recovery(self):
        """Test recovery from large loss."""
        # -50% followed by +100% = back to even
        # (1 - 0.5) * (1 + 1.0) - 1 = 0.5 * 2 - 1 = 0
        percentages = [-0.5, 1.0]

        result = _compound_percentage_returns(percentages)

        self.assertAlmostEqual(result, 0.0, places=5)


class TestGenerateBacktestSummaryMetrics(unittest.TestCase):
    """Tests for generate_backtest_summary_metrics function."""

    # ==========================================================
    # Edge Cases
    # ==========================================================

    def test_empty_list(self):
        """Test with empty list of metrics."""
        result = generate_backtest_summary_metrics([])

        # Should return empty BacktestSummaryMetrics
        self.assertIsNotNone(result)

    def test_all_none_metrics(self):
        """Test with list containing only None values."""
        result = generate_backtest_summary_metrics([None, None, None])

        self.assertIsNotNone(result)

    def test_single_metrics(self):
        """Test with single BacktestMetrics."""
        metrics = create_mock_backtest_metrics(
            total_net_gain=1000,
            number_of_trades=10,
            number_of_trades_closed=8,
        )

        result = generate_backtest_summary_metrics([metrics])

        self.assertEqual(result.total_net_gain, 1000)
        self.assertEqual(result.number_of_trades, 10)
        self.assertEqual(result.number_of_trades_closed, 8)

    # ==========================================================
    # Absolute Values (Summed)
    # ==========================================================

    def test_total_net_gain_summed(self):
        """Test that total_net_gain is summed across periods."""
        metrics1 = create_mock_backtest_metrics(total_net_gain=100)
        metrics2 = create_mock_backtest_metrics(total_net_gain=200)
        metrics3 = create_mock_backtest_metrics(total_net_gain=300)

        result = generate_backtest_summary_metrics([metrics1, metrics2, metrics3])

        # Should be summed: 100 + 200 + 300 = 600
        self.assertEqual(result.total_net_gain, 600)

    def test_total_growth_summed(self):
        """Test that total_growth is summed across periods."""
        metrics1 = create_mock_backtest_metrics(total_growth=500)
        metrics2 = create_mock_backtest_metrics(total_growth=300)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertEqual(result.total_growth, 800)

    def test_number_of_trades_summed(self):
        """Test that number_of_trades is summed across periods."""
        metrics1 = create_mock_backtest_metrics(number_of_trades=10)
        metrics2 = create_mock_backtest_metrics(number_of_trades=15)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertEqual(result.number_of_trades, 25)

    def test_number_of_trades_closed_summed(self):
        """Test that number_of_trades_closed is summed."""
        metrics1 = create_mock_backtest_metrics(number_of_trades_closed=8)
        metrics2 = create_mock_backtest_metrics(number_of_trades_closed=12)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertEqual(result.number_of_trades_closed, 20)

    # ==========================================================
    # Percentage Returns (Money-Weighted, Overlap-Safe)
    # ==========================================================

    def test_percentage_returns_money_weighted(self):
        """Aggregate net-gain % is sum(PnL) / sum(initial capital).

        Each per-run backtest restarts at ``initial_unallocated`` and
        is independent, so chained compounding is fictional.
        Rolling windows further overlap, which would double-count
        calendar periods. The aggregate uses the same definition as
        the per-run metric (PnL / capital) but at bundle scale.
        """
        # Each run: net gain 100 on initial 1000 = 10%.
        # Bundle: 200 / 2000 = 10% (NOT 21% from chained compounding).
        metrics1 = create_mock_backtest_metrics(total_net_gain_percentage=0.10)
        metrics2 = create_mock_backtest_metrics(total_net_gain_percentage=0.10)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(
            result.total_net_gain_percentage, 0.10, places=4
        )

    def test_growth_percentage_money_weighted(self):
        """Growth % uses the same money-weighted definition."""
        metrics1 = create_mock_backtest_metrics(total_growth_percentage=0.20)
        metrics2 = create_mock_backtest_metrics(total_growth_percentage=0.10)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # mock helper sets total_growth=100 and initial_unallocated=1000
        # for each run, so aggregate growth % = 200 / 2000 = 0.10.
        self.assertAlmostEqual(
            result.total_growth_percentage, 0.10, places=4
        )

    # ==========================================================
    # Risk-Adjusted Ratios (Weighted by Time)
    # ==========================================================

    def test_sharpe_ratio_weighted_by_time(self):
        """Test that Sharpe ratio is weighted by time period."""
        # Period 1: 365 days, Sharpe = 2.0
        # Period 2: 365 days, Sharpe = 1.0
        # Weighted average: (2.0 * 365 + 1.0 * 365) / (365 + 365) = 1.5
        metrics1 = create_mock_backtest_metrics(
            sharpe_ratio=2.0, total_number_of_days=365
        )
        metrics2 = create_mock_backtest_metrics(
            sharpe_ratio=1.0, total_number_of_days=365
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(result.sharpe_ratio, 1.5, places=5)

    def test_sharpe_ratio_weighted_unequal_periods(self):
        """Test Sharpe weighted with unequal time periods."""
        # Period 1: 100 days, Sharpe = 3.0
        # Period 2: 300 days, Sharpe = 1.0
        # Weighted: (3.0 * 100 + 1.0 * 300) / 400 = 600 / 400 = 1.5
        metrics1 = create_mock_backtest_metrics(
            sharpe_ratio=3.0, total_number_of_days=100
        )
        metrics2 = create_mock_backtest_metrics(
            sharpe_ratio=1.0, total_number_of_days=300
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(result.sharpe_ratio, 1.5, places=5)

    def test_cagr_weighted_by_time(self):
        """Test that CAGR is weighted by time period."""
        metrics1 = create_mock_backtest_metrics(
            cagr=0.20, total_number_of_days=365
        )
        metrics2 = create_mock_backtest_metrics(
            cagr=0.10, total_number_of_days=365
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Equal weights: (0.20 + 0.10) / 2 = 0.15
        self.assertAlmostEqual(result.cagr, 0.15, places=5)
        self.assertAlmostEqual(
            result.duration_weighted_mean_window_cagr, 0.15, places=5
        )
        self.assertIsNone(result.portfolio_cagr)

    def test_sortino_ratio_weighted_by_time(self):
        """Test that Sortino ratio is weighted by time."""
        metrics1 = create_mock_backtest_metrics(
            sortino_ratio=2.5, total_number_of_days=200
        )
        metrics2 = create_mock_backtest_metrics(
            sortino_ratio=1.5, total_number_of_days=200
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(result.sortino_ratio, 2.0, places=5)

    # ==========================================================
    # Max Drawdown (Worst Value)
    # ==========================================================

    def test_max_drawdown_takes_minimum(self):
        """Test that max drawdown takes the most negative loss."""
        metrics1 = create_mock_backtest_metrics(max_drawdown=-0.10)
        metrics2 = create_mock_backtest_metrics(max_drawdown=-0.30)
        metrics3 = create_mock_backtest_metrics(max_drawdown=-0.15)

        result = generate_backtest_summary_metrics([metrics1, metrics2, metrics3])

        self.assertEqual(result.max_drawdown, -0.30)

    def test_max_drawdown_duration_takes_maximum(self):
        """Test that max drawdown duration takes the longest."""
        metrics1 = create_mock_backtest_metrics(max_drawdown_duration=30)
        metrics2 = create_mock_backtest_metrics(max_drawdown_duration=60)
        metrics3 = create_mock_backtest_metrics(max_drawdown_duration=45)

        result = generate_backtest_summary_metrics([metrics1, metrics2, metrics3])

        # Should be the longest: 60 days
        self.assertEqual(result.max_drawdown_duration, 60)

    # ==========================================================
    # Win Rate (Weighted by Trade Count)
    # ==========================================================

    def test_win_rate_weighted_by_trade_count(self):
        """Test that win rate is weighted by number of closed trades."""
        # Period 1: 10 trades, 80% win rate
        # Period 2: 30 trades, 60% win rate
        # Weighted: (80 * 10 + 60 * 30) / (10 + 30) = 2600 / 40 = 65%
        metrics1 = create_mock_backtest_metrics(
            win_rate=0.8, number_of_trades_closed=10
        )
        metrics2 = create_mock_backtest_metrics(
            win_rate=0.6, number_of_trades_closed=30
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(result.win_rate, 0.65, places=5)

    def test_win_loss_ratio_weighted_by_trade_count(self):
        """Test that win/loss ratio is weighted by trade count."""
        metrics1 = create_mock_backtest_metrics(
            win_loss_ratio=2.0, number_of_trades_closed=10
        )
        metrics2 = create_mock_backtest_metrics(
            win_loss_ratio=1.0, number_of_trades_closed=10
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Equal trade counts: (2.0 + 1.0) / 2 = 1.5
        self.assertAlmostEqual(result.win_loss_ratio, 1.5, places=5)

    # ==========================================================
    # Profit Factor (Recalculated from Totals)
    # ==========================================================

    def test_profit_factor_recalculated(self):
        """Test that profit factor is recalculated from gross profit/loss."""
        # Period 1: gross_profit=300, gross_loss=-100
        # Period 2: gross_profit=200, gross_loss=-50
        # Total: gross_profit=500, gross_loss=150
        # Profit factor = 500 / 150 = 3.33
        metrics1 = create_mock_backtest_metrics(
            gross_profit=300, gross_loss=-100
        )
        metrics2 = create_mock_backtest_metrics(
            gross_profit=200, gross_loss=-50
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(result.profit_factor, 500 / 150, places=3)

    def test_profit_factor_with_no_losses(self):
        """Test profit factor when there are no losses."""
        metrics1 = create_mock_backtest_metrics(
            gross_profit=300, gross_loss=0, profit_factor=float('inf')
        )
        metrics2 = create_mock_backtest_metrics(
            gross_profit=200, gross_loss=0, profit_factor=float('inf')
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Should fallback to weighted average (may be inf or None)
        self.assertIsNotNone(result.profit_factor)

    # ==========================================================
    # Average Trade Metrics (Weighted by Appropriate Count)
    # ==========================================================

    def test_average_trade_return_weighted_by_trades(self):
        """Test average trade return weighted by closed trades."""
        metrics1 = create_mock_backtest_metrics(
            average_trade_return=100, number_of_trades_closed=20
        )
        metrics2 = create_mock_backtest_metrics(
            average_trade_return=50, number_of_trades_closed=20
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Equal weights: (100 + 50) / 2 = 75
        self.assertAlmostEqual(result.average_trade_return, 75.0, places=5)

    # ==========================================================
    # Integration Tests - Realistic Scenarios
    # ==========================================================

    def test_two_equal_periods(self):
        """Test combining two equal-length periods."""
        metrics1 = create_mock_backtest_metrics(
            total_net_gain=1000,
            total_net_gain_percentage=0.10,
            sharpe_ratio=1.5,
            max_drawdown=0.15,
            number_of_trades=20,
            number_of_trades_closed=18,
            win_rate=0.6,
            total_number_of_days=365,
        )
        metrics2 = create_mock_backtest_metrics(
            total_net_gain=500,
            total_net_gain_percentage=0.05,
            sharpe_ratio=1.0,
            max_drawdown=0.10,
            number_of_trades=10,
            number_of_trades_closed=8,
            win_rate=0.5,
            total_number_of_days=365,
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Verify summed values
        self.assertEqual(result.total_net_gain, 1500)
        self.assertEqual(result.number_of_trades, 30)
        self.assertEqual(result.number_of_trades_closed, 26)

        # Verify money-weighted percentage:
        # sum(net_gain) / sum(initial_unallocated)
        # = (1000 + 500) / (1000 + 1000) = 0.75
        self.assertAlmostEqual(
            result.total_net_gain_percentage, 0.75, places=4
        )

        # Verify weighted Sharpe (equal time weights)
        self.assertAlmostEqual(result.sharpe_ratio, 1.25, places=5)

        # Verify worst drawdown
        self.assertEqual(result.max_drawdown, -0.15)
        self.assertEqual(result.worst_window_max_drawdown, -0.15)

        # Verify win rate weighted by trades
        # (0.6 * 18 + 0.5 * 8) / 26 = 1480 / 26 ≈ 56.92%
        expected_win_rate = (0.6 * 18 + 0.5 * 8) / 26
        self.assertAlmostEqual(result.win_rate, expected_win_rate, places=3)

    def test_three_periods_different_lengths(self):
        """Test combining three periods of different lengths."""
        metrics1 = create_mock_backtest_metrics(
            sharpe_ratio=2.0,
            total_number_of_days=100,
        )
        metrics2 = create_mock_backtest_metrics(
            sharpe_ratio=1.5,
            total_number_of_days=200,
        )
        metrics3 = create_mock_backtest_metrics(
            sharpe_ratio=1.0,
            total_number_of_days=100,
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2, metrics3])

        # Weighted: (2.0*100 + 1.5*200 + 1.0*100) / 400 = 600/400 = 1.5
        self.assertAlmostEqual(result.sharpe_ratio, 1.5, places=5)


class TestGenerateBacktestSummaryMetricsCalculationValidity(unittest.TestCase):
    """
    Tests to verify that the aggregation calculations make financial sense.
    """

    def test_money_weighted_aggregation_is_overlap_safe(self):
        """
        Verify the bundle-level percentage uses the money-weighted
        formula (PnL / capital) rather than chained compounding.

        Per-run backtests in this framework each restart at the
        configured initial balance and are independent, so chaining
        ``(1+r1) * (1+r2)`` would invent compounding that never
        actually happened. With overlapping rolling windows this also
        double-counts calendar periods and inflates the result by
        orders of magnitude. Money-weighted aggregation avoids both.

        Example: two independent $1000 runs, each making +$100.
          - Aggregate PnL: $200 over $2000 deployed = 10%.
          - (Chained compounding would have given 21%, which would
            only be correct if profits had been reinvested into a
            single continuous run.)
        """
        metrics1 = create_mock_backtest_metrics(total_net_gain_percentage=0.10)
        metrics2 = create_mock_backtest_metrics(total_net_gain_percentage=0.10)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertAlmostEqual(
            result.total_net_gain_percentage, 0.10, places=4
        )

    def test_weighted_average_makes_sense_for_ratios(self):
        """
        Verify that weighted averaging by time makes sense for ratios.

        A strategy with Sharpe 2.0 over 300 days should count more
        than one with Sharpe 1.0 over 100 days.
        """
        # Better strategy for longer period
        metrics1 = create_mock_backtest_metrics(
            sharpe_ratio=2.0, total_number_of_days=300
        )
        # Worse strategy for shorter period
        metrics2 = create_mock_backtest_metrics(
            sharpe_ratio=1.0, total_number_of_days=100
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # (2.0*300 + 1.0*100) / 400 = 700/400 = 1.75
        # Should be closer to 2.0 than to 1.0
        self.assertAlmostEqual(result.sharpe_ratio, 1.75, places=5)
        self.assertGreater(result.sharpe_ratio, 1.5)

    def test_max_drawdown_worst_case_makes_sense(self):
        """
        Verify that taking worst drawdown makes financial sense.

        If one period had 30% drawdown and another had 10%,
        the combined worst case is 30%, not an average.
        """
        metrics1 = create_mock_backtest_metrics(max_drawdown=0.30)
        metrics2 = create_mock_backtest_metrics(max_drawdown=0.10)

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Should be the worst case
        self.assertEqual(result.max_drawdown, -0.30)

    def test_positive_drawdown_magnitudes_select_largest_value(self):
        metrics = [
            create_mock_backtest_metrics(max_drawdown=value)
            for value in (0.10, 0.40, 0.20)
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertEqual(result.max_drawdown, -0.40)
        self.assertEqual(result.worst_window_max_drawdown, -0.40)

    def test_signed_drawdowns_can_exceed_the_starting_capital(self):
        metrics = [
            create_mock_backtest_metrics(max_drawdown=value)
            for value in (-0.10, -1.40, 0.0)
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertEqual(result.worst_window_max_drawdown, -1.40)
        self.assertEqual(result.max_drawdown, -1.40)

    def test_mixed_drawdown_sign_conventions_are_rejected(self):
        metrics = [
            create_mock_backtest_metrics(max_drawdown=0.10),
            create_mock_backtest_metrics(max_drawdown=-0.20),
        ]

        with self.assertRaisesRegex(ValueError, "mixed max_drawdown"):
            generate_backtest_summary_metrics(metrics)

    def test_saved_three_window_example_uses_independent_window_semantics(self):
        metrics = [
            create_mock_backtest_metrics(
                total_net_gain=-357.6371548259061,
                total_net_gain_percentage=-0.3576371548259061,
                initial_unallocated=1000.0,
                cagr=-0.9322882280,
                max_drawdown=0.4847104799801503,
                total_number_of_days=60,
            ),
            create_mock_backtest_metrics(
                total_net_gain=262.8139376550828,
                total_net_gain_percentage=0.2628139376550828,
                initial_unallocated=1000.0,
                cagr=2.9499778284,
                max_drawdown=0.3043275888,
                total_number_of_days=62,
            ),
            create_mock_backtest_metrics(
                total_net_gain=472.54325839797843,
                total_net_gain_percentage=0.47254325839797843,
                initial_unallocated=1000.0,
                cagr=9.9582976849,
                max_drawdown=0.1793435908,
                total_number_of_days=59,
            ),
        ]

        result = generate_backtest_summary_metrics(
            metrics, expected_window_count=3
        )

        self.assertAlmostEqual(
            result.capital_weighted_window_return,
            0.1259066804090517,
        )
        self.assertAlmostEqual(result.median_window_return, 0.2628139376550828)
        self.assertAlmostEqual(result.worst_window_return, -0.3576371548259061)
        self.assertAlmostEqual(result.best_window_return, 0.47254325839797843)
        self.assertAlmostEqual(
            result.worst_window_max_drawdown, -0.4847104799801503
        )
        self.assertEqual(result.number_of_profitable_windows, 2)
        self.assertAlmostEqual(result.mean_window_duration_days, 181 / 3)
        self.assertEqual(result.aggregation_semantics_version, 1)
        self.assertEqual(result.aggregation_mode, "independent_windows")
        self.assertEqual(result.window_count_evaluated, 3)
        self.assertEqual(result.window_count_expected, 3)
        self.assertTrue(result.complete)
        self.assertIsNone(result.portfolio_cagr)
        # Every input is finite, so no statistic left a window out.
        self.assertEqual(result.statistic_coverage, {})

    def test_missing_capital_makes_capital_weighted_return_unavailable(self):
        metrics1 = create_mock_backtest_metrics(
            total_net_gain=100.0, initial_unallocated=1000.0
        )
        metrics2 = create_mock_backtest_metrics(
            total_net_gain=50.0, initial_unallocated=None
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        self.assertIsNone(result.total_net_gain_percentage)
        self.assertIsNone(result.capital_weighted_window_return)
        self.assertIsNotNone(
            result.capital_weighted_return_unavailable_reason
        )

    def test_win_rate_weighted_by_trades_makes_sense(self):
        """
        Verify that win rate weighted by trades makes financial sense.

        Example:
        - Period 1: 10 trades, 90% win rate (9 wins)
        - Period 2: 90 trades, 50% win rate (45 wins)
        - Combined: 54 wins out of 100 trades = 54% win rate

        NOT: (90 + 50) / 2 = 70% (simple average)
        """
        metrics1 = create_mock_backtest_metrics(
            win_rate=0.9, number_of_trades_closed=10
        )
        metrics2 = create_mock_backtest_metrics(
            win_rate=0.5, number_of_trades_closed=90
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # Weighted: (90*10 + 50*90) / 100 = 5400 / 100 = 54%
        self.assertAlmostEqual(result.win_rate, 0.54, places=3)

    def test_profit_factor_from_totals_makes_sense(self):
        """
        Verify that profit factor calculated from totals is correct.

        profit_factor = total_gross_profit / total_gross_loss
        NOT weighted average of individual profit factors
        """
        # Period 1: profit=200, loss=100, PF=2.0
        # Period 2: profit=100, loss=100, PF=1.0
        # Simple avg of PF: (2.0 + 1.0) / 2 = 1.5 (WRONG)
        # From totals: 300 / 200 = 1.5 (happens to match in this case)

        # Better example:
        # Period 1: profit=400, loss=100, PF=4.0
        # Period 2: profit=100, loss=100, PF=1.0
        # Simple avg: (4.0 + 1.0) / 2 = 2.5 (WRONG)
        # From totals: 500 / 200 = 2.5 (happens to match here too)

        # Even better example:
        # Period 1: profit=300, loss=100, PF=3.0
        # Period 2: profit=200, loss=200, PF=1.0
        # Simple avg: (3.0 + 1.0) / 2 = 2.0 (WRONG)
        # From totals: 500 / 300 = 1.67 (CORRECT)
        metrics1 = create_mock_backtest_metrics(
            gross_profit=300, gross_loss=-100
        )
        metrics2 = create_mock_backtest_metrics(
            gross_profit=200, gross_loss=-200
        )

        result = generate_backtest_summary_metrics([metrics1, metrics2])

        # From totals: 500 / 300 = 1.67
        expected_pf = 500 / 300
        self.assertAlmostEqual(result.profit_factor, expected_pf, places=3)


def _coverage_entry(valid, missing_ids, reason):
    return {
        "valid_window_count": valid,
        "missing_window_ids": missing_ids,
        "reason": reason,
    }


class TestSafeWeightedMeanFiniteInputs(unittest.TestCase):
    """safe_weighted_mean must not propagate NaN or infinity."""

    def test_ignores_nonfinite_values(self):
        # Usable pairs: (1.0, 1) and (3.0, 1); NaN and inf are dropped.
        # (1 * 1 + 3 * 1) / (1 + 1) = 2.0
        result = safe_weighted_mean(
            [1.0, float("nan"), 3.0, float("inf")], [1, 1, 1, 1]
        )
        self.assertEqual(result, 2.0)

    def test_ignores_nonfinite_weights(self):
        # Usable pair: (4.0, 1); the inf and NaN weights are dropped.
        result = safe_weighted_mean(
            [2.0, 4.0, 6.0], [float("inf"), 1, float("nan")]
        )
        self.assertEqual(result, 4.0)

    def test_ignores_bool_values(self):
        # True and numpy.True_ are not statistic values.
        self.assertEqual(
            safe_weighted_mean([True, np.bool_(True), 2.0], [1, 1, 1]), 2.0
        )

    def test_decimal_values_keep_decimal_result(self):
        # (1 * 1 + 3 * 3) / (1 + 3) = 10 / 4 = 2.5, a Decimal as on main.
        result = safe_weighted_mean([Decimal(1), Decimal(3)], [1, 3])
        self.assertIsInstance(result, Decimal)
        self.assertEqual(result, Decimal("2.5"))


class TestFiniteInputPolicyAndStatisticCoverage(unittest.TestCase):
    """Issue #642: finite-input/denominator policy and coverage."""

    def test_nan_window_cagr_is_unavailable_with_coverage(self):
        # One window, expected one window. Its CAGR is NaN, so the
        # duration-weighted CAGR has no valid input: None, not NaN.
        metrics = create_mock_backtest_metrics(cagr=float("nan"))

        result = generate_backtest_summary_metrics(
            [metrics], expected_window_count=1
        )

        self.assertIsNone(result.duration_weighted_mean_window_cagr)
        self.assertIsNone(result.cagr)
        # Global completeness still describes evaluated windows only.
        self.assertTrue(result.complete)
        expected = _coverage_entry(0, [0], "nonfinite_value")
        self.assertEqual(
            result.statistic_coverage["duration_weighted_mean_window_cagr"],
            expected,
        )
        self.assertEqual(result.statistic_coverage["cagr"], expected)
        # Sharpe (1.5 over 365 days) is untouched and has no entry.
        self.assertEqual(result.sharpe_ratio, 1.5)
        self.assertNotIn("sharpe_ratio", result.statistic_coverage)

    def test_infinite_duration_makes_duration_statistics_unavailable(self):
        metrics = create_mock_backtest_metrics(
            total_number_of_days=float("inf")
        )

        result = generate_backtest_summary_metrics([metrics])

        self.assertIsNone(result.mean_window_duration_days)
        self.assertIsNone(result.duration_weighted_mean_window_cagr)
        self.assertIsNone(result.duration_weighted_mean_window_sharpe_ratio)
        expected = _coverage_entry(0, [0], "invalid_duration")
        for name in (
            "mean_window_duration_days",
            "duration_weighted_mean_window_cagr",
            "duration_weighted_mean_window_sharpe_ratio",
            "trades_per_year",
        ):
            self.assertEqual(result.statistic_coverage[name], expected)
        # Totals and the paired return do not depend on duration:
        # 100 / 1000 = 0.1.
        self.assertEqual(result.total_net_gain, 100.0)
        self.assertAlmostEqual(result.capital_weighted_window_return, 0.1)
        self.assertNotIn("total_net_gain", result.statistic_coverage)

    def test_zero_and_negative_durations_are_invalid(self):
        # Only window 0 has a usable duration (100 days), so every
        # duration-weighted mean is window 0's value.
        metrics = [
            create_mock_backtest_metrics(cagr=0.10, total_number_of_days=100),
            create_mock_backtest_metrics(cagr=0.50, total_number_of_days=0),
            create_mock_backtest_metrics(cagr=0.90, total_number_of_days=-30),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.cagr, 0.10)
        self.assertEqual(result.mean_window_duration_days, 100)
        expected = _coverage_entry(1, [1, 2], "invalid_duration")
        self.assertEqual(result.statistic_coverage["cagr"], expected)
        self.assertEqual(
            result.statistic_coverage["mean_window_duration_days"], expected
        )

    def test_statistic_from_one_of_two_windows_names_missing_window(self):
        # Window 0 Sharpe 1.5, window 1 Sharpe NaN, equal durations.
        # The mean uses window 0 only: 1.5 * 365 / 365 = 1.5.
        metrics = [
            create_mock_backtest_metrics(sharpe_ratio=1.5),
            create_mock_backtest_metrics(sharpe_ratio=float("nan")),
        ]

        result = generate_backtest_summary_metrics(
            metrics, expected_window_count=2
        )

        self.assertEqual(result.sharpe_ratio, 1.5)
        self.assertEqual(
            result.statistic_coverage["sharpe_ratio"],
            _coverage_entry(1, [1], "nonfinite_value"),
        )
        # Global counts stay accurate.
        self.assertEqual(result.window_count_evaluated, 2)
        self.assertEqual(result.window_count_expected, 2)
        self.assertEqual(result.window_count_missing, 0)
        self.assertTrue(result.complete)
        # CAGR is 0.12 in both windows and keeps full coverage.
        self.assertAlmostEqual(result.cagr, 0.12)
        self.assertNotIn("cagr", result.statistic_coverage)

    def test_regenerated_summary_ids_index_the_run_list(self):
        # Run 0 has no metrics; run 1 has a NaN Sharpe. The id must
        # point at run 1 in the backtest's own run list.
        runs = [
            SimpleNamespace(backtest_metrics=None),
            SimpleNamespace(
                backtest_metrics=create_mock_backtest_metrics(
                    sharpe_ratio=float("nan")
                )
            ),
        ]

        result = _regenerate_summary(runs)

        self.assertEqual(
            result.statistic_coverage["sharpe_ratio"],
            _coverage_entry(0, [1], "nonfinite_value"),
        )

    def test_mixed_reasons_are_joined(self):
        metrics = [
            create_mock_backtest_metrics(cagr=0.12),
            create_mock_backtest_metrics(cagr=None),
            create_mock_backtest_metrics(cagr=float("nan")),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.cagr, 0.12)
        self.assertEqual(
            result.statistic_coverage["cagr"],
            _coverage_entry(1, [1, 2], "missing_value; nonfinite_value"),
        )

    def test_nan_total_is_excluded_not_propagated(self):
        # Window 0 gains 100 on 1000 capital; window 1's gain is NaN.
        metrics = [
            create_mock_backtest_metrics(total_net_gain=100.0),
            create_mock_backtest_metrics(total_net_gain=float("nan")),
        ]

        result = generate_backtest_summary_metrics(metrics)

        # Sum of finite totals: 100.
        self.assertEqual(result.total_net_gain, 100.0)
        self.assertEqual(
            result.statistic_coverage["total_net_gain"],
            _coverage_entry(1, [1], "nonfinite_value"),
        )
        # Paired return needs every window's P&L: unavailable.
        self.assertIsNone(result.capital_weighted_window_return)
        self.assertIsNotNone(
            result.capital_weighted_return_unavailable_reason
        )
        self.assertEqual(
            result.statistic_coverage["capital_weighted_window_return"],
            _coverage_entry(1, [1], "nonfinite_value"),
        )
        # Duration-weighted average uses window 0 only: 100.
        self.assertEqual(result.average_net_gain, 100.0)

    def test_total_without_any_valid_window_is_unavailable_not_zero(self):
        metrics = [
            create_mock_backtest_metrics(total_growth=None),
            create_mock_backtest_metrics(total_growth=None),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertIsNone(result.total_growth)
        self.assertEqual(
            result.statistic_coverage["total_growth"],
            _coverage_entry(0, [0, 1], "missing_value"),
        )

    def test_loss_and_growth_percentages_do_not_depend_on_net_pnl(self):
        # Capital 1000 each, loss 20 each, growth 120 each; window 1's
        # net P&L is missing. Loss = (20 + 20) / 2000 = 0.02 and
        # growth = (120 + 120) / 2000 = 0.12; only the return is
        # unavailable.
        metrics = [
            create_mock_backtest_metrics(total_loss=20.0, total_growth=120.0),
            create_mock_backtest_metrics(
                total_loss=20.0, total_growth=120.0, total_net_gain=None
            ),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.total_loss_percentage, 0.02)
        self.assertAlmostEqual(result.total_growth_percentage, 0.12)
        self.assertIsNone(result.capital_weighted_window_return)
        self.assertNotIn("total_loss_percentage", result.statistic_coverage)

    def test_partial_loss_total_does_not_divide_by_full_capital(self):
        # Losses: 50 and missing; capital 1000 and 1000. Dividing the
        # partial 50 by 2000 would understate the loss percentage, so
        # the percentage is unavailable and names window 1.
        metrics = [
            create_mock_backtest_metrics(total_loss=50.0),
            create_mock_backtest_metrics(total_loss=None),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertEqual(result.total_loss, 50.0)
        self.assertIsNone(result.total_loss_percentage)
        self.assertEqual(
            result.statistic_coverage["total_loss_percentage"],
            _coverage_entry(1, [1], "missing_value"),
        )

    def test_invalid_capital_is_recorded_for_paired_return(self):
        metrics = [
            create_mock_backtest_metrics(initial_unallocated=1000.0),
            create_mock_backtest_metrics(initial_unallocated=0.0),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertIsNone(result.capital_weighted_window_return)
        self.assertEqual(
            result.statistic_coverage["total_net_gain_percentage"],
            _coverage_entry(1, [1], "invalid_capital"),
        )

    def test_return_distribution_records_nonfinite_window_return(self):
        # Window returns: 0.10 and +inf. Only 0.10 is usable, so the
        # median, worst and best are all 0.10 and one window is profitable.
        metrics = [
            create_mock_backtest_metrics(total_net_gain_percentage=0.10),
            create_mock_backtest_metrics(
                total_net_gain_percentage=float("inf")
            ),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.median_window_return, 0.10)
        self.assertAlmostEqual(result.worst_window_return, 0.10)
        self.assertAlmostEqual(result.best_window_return, 0.10)
        self.assertEqual(result.number_of_profitable_windows, 1)
        expected = _coverage_entry(1, [1], "nonfinite_value")
        for name in (
            "median_window_return",
            "worst_window_return",
            "best_window_return",
            "number_of_profitable_windows",
            "return_consistency",
        ):
            self.assertEqual(result.statistic_coverage[name], expected)

    def test_zero_trade_window_neither_contributes_nor_is_missing(self):
        # Closed trades 8, 0 and -2. Window 1 has no trades, so it has
        # no win rate observation. Window 2's count is invalid. Only
        # window 0 contributes: 0.6 * 8 / 8 = 0.6.
        metrics = [
            create_mock_backtest_metrics(
                win_rate=0.6, number_of_trades_closed=8
            ),
            create_mock_backtest_metrics(
                win_rate=0.0, number_of_trades_closed=0
            ),
            create_mock_backtest_metrics(
                win_rate=0.9, number_of_trades_closed=-2
            ),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.win_rate, 0.6)
        self.assertEqual(
            result.statistic_coverage["win_rate"],
            _coverage_entry(1, [2], "invalid_trade_count"),
        )

    def test_negative_count_is_not_summed(self):
        # Closed counts 5 and -2: the total is 5, not 3.
        result = generate_backtest_summary_metrics([
            create_mock_backtest_metrics(number_of_trades_closed=5),
            create_mock_backtest_metrics(number_of_trades_closed=-2),
        ])
        self.assertEqual(result.number_of_trades_closed, 5)
        self.assertEqual(
            result.statistic_coverage["number_of_trades_closed"],
            _coverage_entry(1, [1], "invalid_trade_count"),
        )

    def test_invalid_trade_counts_are_rejected_everywhere(self):
        # Closed counts 8 and +inf, win rates 0.6 and 0.9. Window 1's
        # count is invalid for the weighted win rate, the closed-trade
        # total, the windows-with-trades count and the win-rate
        # dispersion, which then has one observation and is unavailable.
        metrics = [
            create_mock_backtest_metrics(
                win_rate=0.6, number_of_trades_closed=8
            ),
            create_mock_backtest_metrics(
                win_rate=0.9, number_of_trades_closed=float("inf")
            ),
        ]

        result = generate_backtest_summary_metrics(metrics)

        expected = _coverage_entry(1, [1], "invalid_trade_count")
        self.assertAlmostEqual(result.win_rate, 0.6)
        self.assertEqual(result.number_of_trades_closed, 8)
        self.assertEqual(result.number_of_windows_with_trades, 1)
        self.assertIsNone(result.win_rate_consistency)
        self.assertIsNone(result.win_rate_stability)
        for name in (
            "win_rate",
            "number_of_trades_closed",
            "number_of_windows_with_trades",
            "win_rate_consistency",
        ):
            self.assertEqual(result.statistic_coverage[name], expected)

    def test_composite_profitable_ratio_uses_known_returns(self):
        # Returns 0.1 and missing; win rates and Sharpe are equal, so
        # their consistency components are 1. Return consistency needs
        # two returns and is unavailable. The profitable-window ratio is
        # 1 of 1 known returns, so the score is
        # (0.25 * 1 + 0.20 * 1 + 0.20 * 1) / 0.65 = 1.0
        # (main used 1 of 2 windows and gave 0.55 / 0.65).
        metrics = [
            create_mock_backtest_metrics(total_net_gain_percentage=0.1),
            create_mock_backtest_metrics(total_net_gain_percentage=None),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.consistency_score, 1.0)
        self.assertAlmostEqual(result.stability_score, 1.0)
        self.assertEqual(
            result.statistic_coverage["consistency_score"],
            {"missing_window_ids": [1], "reason": "missing_value"},
        )

    def test_composite_without_known_returns_drops_profitable_ratio(self):
        # No known return: the profitable-window component is left out
        # instead of counting as 0, so (0.25 * 1 + 0.20 * 1) / 0.45 = 1.0.
        metrics = [
            create_mock_backtest_metrics(total_net_gain_percentage=None),
            create_mock_backtest_metrics(total_net_gain_percentage=None),
        ]

        result = generate_backtest_summary_metrics(metrics)

        self.assertAlmostEqual(result.consistency_score, 1.0)

    def test_profit_factor_policy(self):
        inf = math.inf
        cases = [
            # Gross (profit, loss, stored factor) per window, expected
            # factor, expected coverage entry.
            # Every window reports both, profit without loss: +inf.
            ([(300, 0, inf), (0, 0, 0.0)], inf, None),
            # Zero total loss falls back to the stored factor, as on
            # main; a stored -inf is left out (main gave -inf).
            ([(0, 0, -inf)], None,
             _coverage_entry(0, [0], "nonfinite_value")),
            # Windows with both totals: 120 / 20 = 6 (main used 120 / 30).
            ([(120, 20, 6.0), (None, 10, 2.0)], 6.0,
             _coverage_entry(1, [1], "missing_value")),
            # Window 1's gross profit is unknown, so window 0's +inf
            # cannot be combined (main gave 60 / 40 = 1.5).
            ([(60, 0, inf), (None, 40, 2.0)], None,
             _coverage_entry(0, [0], "nonfinite_value")),
            # A stored Decimal sNaN is invalid, not an error.
            ([(None, None, Decimal("sNaN"))], None,
             _coverage_entry(0, [0], "nonfinite_value")),
            # No gross totals: finite mean of stored factors, -inf left
            # out, so 2.0 (main gave -inf).
            ([(None, None, 2.0), (None, None, -inf)], 2.0,
             _coverage_entry(1, [1], "nonfinite_value")),
            # No gross totals, window 0 had no losses and window 1 did:
            # the aggregate is unknown (main gave +inf).
            ([(None, None, inf), (None, None, 2.0)], None,
             _coverage_entry(0, [0], "nonfinite_value")),
            # No gross totals and no losses in any window: +inf.
            ([(None, None, inf), (None, None, inf)], inf, None),
        ]
        for windows, expected, entry in cases:
            with self.subTest(windows=windows):
                result = generate_backtest_summary_metrics([
                    create_mock_backtest_metrics(
                        gross_profit=profit, gross_loss=loss,
                        profit_factor=stored,
                    )
                    for profit, loss, stored in windows
                ])
                self.assertEqual(result.profit_factor, expected)
                self.assertEqual(
                    result.statistic_coverage.get("profit_factor"), entry
                )

    def test_numpy_durations_are_normalised(self):
        # float32 10 and float64 20 days: mean (10 + 20) / 2 = 15.
        metrics = [
            create_mock_backtest_metrics(
                total_number_of_days=np.float32(10)
            ),
            create_mock_backtest_metrics(
                total_number_of_days=np.float64(20)
            ),
        ]
        result = generate_backtest_summary_metrics(metrics)
        self.assertEqual(result.mean_window_duration_days, 15.0)

        # int64 10 and 11 days: (10 + 11) / 2 = 10.5.
        metrics = [
            create_mock_backtest_metrics(total_number_of_days=np.int64(10)),
            create_mock_backtest_metrics(total_number_of_days=np.int64(11)),
        ]
        result = generate_backtest_summary_metrics(metrics)
        self.assertEqual(result.mean_window_duration_days, 10.5)

    def test_numpy_scalars_are_written_as_numbers(self):
        # VaR 0.125 in both windows; 5 closed trades each, total 10.
        metrics = [
            create_mock_backtest_metrics(
                var_95=np.float32(0.125),
                number_of_trades_closed=np.int64(5),
            )
            for _ in range(2)
        ]

        result = generate_backtest_summary_metrics(metrics)

        data = json.loads(json.dumps(result.to_dict(), default=str))
        self.assertEqual(data["var_95"], 0.125)
        self.assertEqual(data["number_of_trades_closed"], 10)
        flat = BacktestIndexRow(summary_metrics=result).to_flat_dict()
        self.assertEqual(flat["summary.var_95"], 0.125)
        self.assertEqual(flat["summary.number_of_trades_closed"], 10)

    def test_numpy_longdouble_reaches_the_flat_row(self):
        result = generate_backtest_summary_metrics([
            create_mock_backtest_metrics(var_95=np.longdouble("0.125"))
        ])
        flat = BacktestIndexRow(summary_metrics=result).to_flat_dict()
        self.assertEqual(flat["summary.var_95"], 0.125)

    def test_no_valid_return_leaves_profitable_count_unavailable(self):
        result = generate_backtest_summary_metrics([
            create_mock_backtest_metrics(total_net_gain_percentage=None),
            create_mock_backtest_metrics(total_net_gain_percentage=None),
        ])
        self.assertIsNone(result.number_of_profitable_windows)

    def test_single_window_records_dispersion_diagnostics(self):
        # Too few windows for dispersion, but the invalid inputs are
        # still reported.
        result = generate_backtest_summary_metrics([
            create_mock_backtest_metrics(
                total_net_gain_percentage=None, sharpe_ratio=math.nan
            )
        ])
        self.assertEqual(
            result.statistic_coverage["return_consistency"],
            _coverage_entry(0, [0], "missing_value"),
        )
        self.assertEqual(
            result.statistic_coverage["sharpe_stability"],
            _coverage_entry(0, [0], "nonfinite_value"),
        )

    def test_nonfinite_inputs_produce_strict_json(self):
        # Exercised cases only: NaN or infinite inputs, no legitimate
        # +inf profit factor.
        cases = [
            [create_mock_backtest_metrics(cagr=float("nan"))],
            [create_mock_backtest_metrics(total_number_of_days=float("inf"))],
            [
                create_mock_backtest_metrics(),
                create_mock_backtest_metrics(
                    total_net_gain=float("nan"),
                    sharpe_ratio=float("-inf"),
                    total_net_gain_percentage=float("nan"),
                ),
            ],
        ]
        for metrics in cases:
            result = generate_backtest_summary_metrics(metrics)
            # Raises ValueError if any NaN or infinity is emitted.
            json.dumps(result.to_dict(), allow_nan=False)

    def test_empty_input_has_empty_coverage(self):
        result = generate_backtest_summary_metrics([])
        self.assertEqual(result.statistic_coverage, {})


_RESOURCES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    ))),
    "resources",
)
REFERENCE_FIXTURES = {
    "0aa37205": "backtest_reports_for_testing/0aa37205",
    "backtest_one": "test_data/backtests/backtest_one",
    "backtest_two": "test_data/backtests/backtest_two",
}
REFERENCE_HAND_CASES = {
    "fractional_capital": [
        dict(total_net_gain=0.01, initial_unallocated=0.1),
        dict(total_net_gain=0.02, initial_unallocated=0.2),
        dict(total_net_gain=0.03, initial_unallocated=0.3),
    ],
    "large_integer_pnl": [
        dict(total_net_gain=9007199254740993, initial_unallocated=3),
    ],
    "cancelling_loss_signs": [
        dict(gross_profit=120, gross_loss=20, profit_factor=6),
        dict(gross_profit=80, gross_loss=-20, profit_factor=4),
    ],
    "negative_gross_profit": [
        dict(gross_profit=-60, gross_loss=0, profit_factor=-2),
    ],
    "unequal_windows": [
        dict(
            total_net_gain=100, initial_unallocated=1000, cagr=0.125,
            sharpe_ratio=2.0, total_number_of_days=10, win_rate=0.6,
            number_of_trades_closed=5,
        ),
        dict(
            total_net_gain=40, initial_unallocated=400, cagr=0.25,
            sharpe_ratio=0.5, total_number_of_days=30, win_rate=0.5,
            number_of_trades_closed=2,
        ),
    ],
}


def reference_case_metrics(name):
    if name in REFERENCE_FIXTURES:
        pattern = os.path.join(
            _RESOURCES, REFERENCE_FIXTURES[name], "runs", "*", "metrics.json"
        )
        return [BacktestMetrics.open(path) for path in sorted(glob(pattern))]
    return [
        create_mock_backtest_metrics(**kwargs)
        for kwargs in REFERENCE_HAND_CASES[name]
    ]


class TestValidInputsMatchPreviousResults(unittest.TestCase):
    """Compare uncovered fields with the pre-policy reference at 9a738bbe."""

    def test_valid_inputs_match_reference(self):
        with open(
            os.path.join(_RESOURCES, "summary_metrics_reference.json")
        ) as file:
            reference = json.load(file)

        for name, expected in reference.items():
            metrics = reference_case_metrics(name)
            self.assertTrue(metrics, name)
            result = generate_backtest_summary_metrics(metrics).to_dict()
            coverage = result["statistic_coverage"]
            for field, value in expected.items():
                if field in coverage:
                    continue
                with self.subTest(case=name, field=field):
                    actual = result[field]
                    # Python 3.12 changed float summation. The same inputs
                    # round up to two representable steps apart on 3.10/11.
                    if (type(value) is float and math.isfinite(value)
                            and value != 0):
                        self.assertIs(type(actual), float)
                        self.assertTrue(math.isfinite(actual))
                        np.testing.assert_array_max_ulp(
                            actual, value, maxulp=2
                        )
                    else:
                        self.assertEqual(repr(actual), repr(value))


if __name__ == "__main__":
    unittest.main()
