"""Market orders fill at the open of the candle after the signal candle,
in event backtests and in StrategyScenario."""
import tempfile
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from unittest import TestCase

import pandas as pd

from investing_algorithm_framework import (
    BacktestDateRange, BacktestEngine, BacktestWindow, DataSource, DataType,
    PandasOHLCVDataProvider, RESOURCE_DIRECTORY, Schedule, StrategyScenario,
    Study, TimeUnit, TradingStrategy, Universe, create_app,
)
from investing_algorithm_framework.infrastructure.database import \
    teardown_sqlalchemy

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
WARMUP = 3
# Every price is unique, so a fill price identifies its candle
CANDLES = pd.DataFrame({
    "Datetime": [START + timedelta(days=i) for i in range(12)],
    "Open": [100.0 + 10 * i for i in range(12)],
    "High": [108.0 + 10 * i for i in range(12)],
    "Low": [99.0 + 10 * i for i in range(12)],
    "Close": [107.0 + 10 * i for i in range(12)],
    "Volume": [1000.0] * 12,
})


class OneMarketOrderStrategy(TradingStrategy):
    schedule = Schedule.every(1, TimeUnit.DAY)
    symbols = ["BTC"]
    data_sources = [DataSource(
        symbol="BTC/EUR", data_type=DataType.OHLCV, time_frame="1d",
        warmup_window=WARMUP, market="BITVAVO", identifier="btc",
        pandas=True,
    )]
    signal_candle_open = None

    def run_strategy(self, context, data):
        # StrategyScenario.step() reads these after every run
        self.traces, self.last_signals = [], []

        if self.signal_candle_open is None:
            self.signal_candle_open = data["btc"]["Open"].iloc[-1]
            context.create_market_order("BTC", order_side="BUY", amount=1)


class TestMarketOrderFillCandle(TestCase):

    def test_event_backtest(self):
        with ExitStack() as stack:
            resource_directory = stack.enter_context(
                tempfile.TemporaryDirectory()
            )
            stack.callback(teardown_sqlalchemy)
            app = create_app(config={RESOURCE_DIRECTORY: resource_directory})
            app.add_market(
                market="BITVAVO", trading_symbol="EUR", initial_balance=1000,
            )
            app.add_data_provider(PandasOHLCVDataProvider(
                dataframe=CANDLES.copy(), symbol="BTC/EUR", time_frame="1d",
                market="BITVAVO", warmup_window=WARMUP,
            ), priority=1)
            strategy = OneMarketOrderStrategy()
            backtests = app.run_backtest(strategy=strategy, study=Study(
                universe=Universe(market="BITVAVO", trading_symbol="EUR"),
                engines=[BacktestEngine.EVENT_DRIVEN],
                backtest_windows=[BacktestWindow(
                    train_range=BacktestDateRange(
                        start_date=START + timedelta(days=WARMUP),
                        end_date=START + timedelta(days=11),
                    ),
                )],
            ))
            run = next(backtests.iter_backtests()).get_all_backtest_runs()[0]

        self.assertEqual(1, len(run.orders))
        self.assertEqual(
            strategy.signal_candle_open + 10, run.orders[0].price
        )

    def test_strategy_scenario(self):
        strategy = OneMarketOrderStrategy()
        with StrategyScenario(
            strategy, initial_cash=1000, trading_symbol="EUR",
            market="BITVAVO", start=START + timedelta(days=WARMUP),
            data_generator=lambda at: {"btc": CANDLES.copy()},
        ) as scenario:
            scenario.step()
            filled = scenario.step().filled_orders

        self.assertEqual(1, len(filled))
        self.assertEqual(strategy.signal_candle_open + 10, filled[0].price)
