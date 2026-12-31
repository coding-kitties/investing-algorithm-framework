"""Pipelines read the newest completed candle in event backtests."""
import tempfile
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from unittest import TestCase

import pandas as pd

from investing_algorithm_framework import (
    AverageDollarVolume, BacktestDateRange, BacktestEngine, BacktestWindow,
    DataSource, DataType, PandasOHLCVDataProvider, Pipeline,
    RESOURCE_DIRECTORY, Returns, Schedule, Study, TimeUnit, TradingStrategy,
    Universe, create_app,
)
from investing_algorithm_framework.infrastructure.database import \
    teardown_sqlalchemy

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
WARMUP = 3
CLOSES = {
    "BTC": [100.0 + 10 * i for i in range(12)],
    "ETH": [100.0 + 5 * i for i in range(12)],
    "DOT": [100.0 - i for i in range(12)],
}


class _Momentum(Pipeline):
    momentum = Returns(window=1)
    universe = AverageDollarVolume(window=1).top(2)


class _RecordingStrategy(TradingStrategy):
    schedule = Schedule.every(1, TimeUnit.DAY)
    symbols = list(CLOSES)
    pipelines = [_Momentum]
    data_sources = [
        DataSource(
            symbol=f"{symbol}/EUR", data_type=DataType.OHLCV, time_frame="1d",
            warmup_window=WARMUP, market="BITVAVO", identifier=symbol,
        )
        for symbol in CLOSES
    ]

    def generate_signals(self, context, data):
        self.screens.append(
            (data["BTC"]["Datetime"][-1], data["_Momentum"])
        )
        return []


class TestEventBacktestPipeline(TestCase):

    def test_output_is_the_newest_completed_candle(self):
        strategy = _RecordingStrategy()
        strategy.screens = []

        with ExitStack() as stack:
            resource_directory = stack.enter_context(
                tempfile.TemporaryDirectory()
            )
            stack.callback(teardown_sqlalchemy)
            app = create_app(config={RESOURCE_DIRECTORY: resource_directory})
            app.add_market(
                market="BITVAVO", trading_symbol="EUR", initial_balance=1000,
            )
            for symbol, closes in CLOSES.items():
                app.add_data_provider(PandasOHLCVDataProvider(
                    dataframe=pd.DataFrame({
                        "Datetime": [
                            START + timedelta(days=i)
                            for i in range(len(closes))
                        ],
                        "Open": closes, "High": closes, "Low": closes,
                        "Close": closes, "Volume": [1000.0] * len(closes),
                    }),
                    symbol=f"{symbol}/EUR", time_frame="1d",
                    market="BITVAVO", warmup_window=WARMUP,
                    data_provider_identifier=symbol,
                ), priority=1)
            app.run_backtest(strategy=strategy, study=Study(
                universe=Universe(market="BITVAVO", trading_symbol="EUR"),
                engines=[BacktestEngine.EVENT_DRIVEN],
                backtest_windows=[BacktestWindow(
                    train_range=BacktestDateRange(
                        start_date=START + timedelta(days=WARMUP),
                        end_date=START + timedelta(days=10),
                    ),
                )],
            ))

        self.assertEqual(8, len(strategy.screens))
        for candle, screen in strategy.screens:
            day = (candle - START).days
            with self.subTest(candle=candle):
                self.assertEqual(
                    dict(screen.select("symbol", "momentum").rows()),
                    {
                        f"{symbol}/EUR":
                            CLOSES[symbol][day] / CLOSES[symbol][day - 1] - 1
                        for symbol in ("BTC", "ETH")
                    },
                )
