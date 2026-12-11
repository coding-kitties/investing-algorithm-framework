"""
Runs the example strategy through a real event-driven backtest of the
framework, with synthetic daily BTC/EUR prices and AssetFeed answers from a
stand-in client, so it needs no network and no API key.
"""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import pandas as pd

from asset_feed_example import FEEDS, MoodStrategy
from quantrig_asset_feed import AssetFeedDataProvider
from test_quantrig_asset_feed import NOW, TODAY, FakeClient

try:
    from quantrig import (
        BacktestDateRange,
        BacktestEngine,
        BacktestWindow,
        PandasOHLCVDataProvider,
        RESOURCE_DIRECTORY,
        Study,
        Universe,
        create_app,
    )
except ImportError:
    from investing_algorithm_framework import (
        BacktestDateRange,
        BacktestEngine,
        BacktestWindow,
        PandasOHLCVDataProvider,
        RESOURCE_DIRECTORY,
        Study,
        Universe,
        create_app,
    )


def prices():
    days = [
        datetime.combine(
            TODAY - timedelta(days=offset), datetime.min.time(),
            timezone.utc,
        )
        for offset in range(120, -1, -1)
    ]
    close = [30000.0 + 50.0 * number for number in range(len(days))]
    return pd.DataFrame({
        "Datetime": days,
        "Open": close,
        "High": [value * 1.01 for value in close],
        "Low": [value * 0.99 for value in close],
        "Close": close,
        "Volume": [10.0] * len(days),
    })


def run_backtest(start, end, client, resource_directory):
    app = create_app(
        name="asset_feed_example_test",
        config={RESOURCE_DIRECTORY: resource_directory},
    )
    app.add_market(market="BITVAVO", trading_symbol="EUR", initial_balance=1000)
    app.add_data_provider(
        PandasOHLCVDataProvider(
            dataframe=prices(),
            symbol="BTC/EUR",
            time_frame="1d",
            market="BITVAVO",
            data_provider_identifier="btc_eur_prices",
        ),
        priority=1,
    )
    app.add_data_provider(
        AssetFeedDataProvider(
            feeds=FEEDS, client=client, clock=lambda: NOW
        )
    )
    window = BacktestWindow(
        train_range=BacktestDateRange(start_date=start, end_date=end)
    )
    study = Study(
        universe=Universe(market="BITVAVO", trading_symbol="EUR"),
        backtest_windows=[window],
        engines=[BacktestEngine.EVENT_DRIVEN],
    )
    return app.run_backtest(strategy=MoodStrategy(), study=study)


class TestExampleBacktest(unittest.TestCase):

    def test_the_strategy_runs_on_the_provider_inside_the_history(self):
        client = FakeClient()
        start = datetime(2026, 11, 1, tzinfo=timezone.utc)
        end = datetime(2026, 11, 20, tzinfo=timezone.utc)

        with tempfile.TemporaryDirectory() as resources:
            backtests = run_backtest(start, end, client, resources)
            backtest = next(backtests.iter_backtests())

        run = backtest.get_backtest_run(BacktestDateRange(start, end))
        self.assertGreater(len(run.get_portfolio_snapshots()), 0)
        self.assertEqual(1, run.number_of_trades)
        self.assertEqual(
            {("BTC", "mentions", 365), ("BTC", "index", 365)},
            set(client.calls),
        )

    def test_a_period_older_than_the_history_is_refused(self):
        client = FakeClient()
        start = datetime(2025, 11, 1, tzinfo=timezone.utc)
        end = datetime(2025, 11, 20, tzinfo=timezone.utc)

        with tempfile.TemporaryDirectory() as resources:
            with self.assertRaises(Exception) as raised:
                run_backtest(start, end, client, resources)

        self.assertIn("No data provider found", str(raised.exception))
        self.assertEqual([], client.calls)
