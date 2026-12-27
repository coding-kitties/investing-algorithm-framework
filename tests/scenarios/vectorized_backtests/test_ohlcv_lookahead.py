from tempfile import TemporaryDirectory
from unittest import TestCase

import pandas as pd

from investing_algorithm_framework import (
    BacktestDateRange, BacktestEngine, BacktestWindow, DataSource,
    PandasOHLCVDataProvider, PositionSize, RESOURCE_DIRECTORY, Schedule,
    SignalSide, Study, TimeUnit, TradingStrategy, Universe, create_app,
    signal_series_from_column,
)


class DailyCloseStrategy(TradingStrategy):
    schedule = Schedule.every(1, TimeUnit.HOUR)
    symbols = ["BTC"]
    data_sources = [
        DataSource(
            identifier=f"btc-{timeframe}", symbol="BTC/EUR",
            market="BITVAVO", data_type="ohlcv", time_frame=timeframe,
            warmup_window=2, pandas=True,
        )
        for timeframe in ("1h", "1d")
    ]
    position_sizes = [PositionSize(symbol="BTC", percentage_of_portfolio=20)]

    def generate_signal_series(self, data):
        daily = data["btc-1d"].copy()
        daily["enter"] = daily["Close"] > 125
        daily["exit"] = daily.index == pd.Timestamp("2024-01-13", tz="UTC")
        yield signal_series_from_column(
            daily, "enter", side=SignalSide.OPEN_LONG, symbol="BTC",
        )
        yield signal_series_from_column(
            daily, "exit", side=SignalSide.CLOSE_LONG, symbol="BTC",
        )


class TestVectorOHLCVLookahead(TestCase):
    def test_daily_signal_and_hourly_fill_use_completed_candles(self):
        daily_open = pd.Timestamp("2024-01-11", tz="UTC")
        daily_close = daily_open + pd.Timedelta(days=1)
        with TemporaryDirectory() as directory:
            app = create_app(config={RESOURCE_DIRECTORY: directory})
            app.add_market(
                market="BITVAVO", trading_symbol="EUR", initial_balance=10000,
            )
            for timeframe in ("1d", "1h"):
                dates = pd.date_range(
                    "2024-01-01", "2024-01-16", freq=timeframe,
                    tz="UTC", name="Datetime",
                )
                frame = pd.DataFrame(100.0, index=dates, columns=[
                    "Open", "High", "Low", "Close", "Volume",
                ])
                if timeframe == "1d":
                    frame.loc[daily_open, ["High", "Close"]] = 150.0
                else:
                    previous_hour = daily_close - pd.Timedelta(hours=1)
                    frame.loc[previous_hour, ["High", "Close"]] = 150.0
                    frame.loc[daily_close, ["Open", "High", "Close"]] = (
                        150.0, 175.0, 175.0,
                    )
                app.add_data_provider(PandasOHLCVDataProvider(
                    frame, "BTC/EUR", timeframe, "BITVAVO", warmup_window=2,
                ))
            app.add_strategy(DailyCloseStrategy())
            date_range = BacktestDateRange(
                start_date=daily_open.to_pydatetime(),
                end_date=(daily_close + pd.Timedelta(days=2)).to_pydatetime(),
            )
            results = app.run_backtest(study=Study(
                universe=Universe(market="BITVAVO", trading_symbol="EUR"),
                backtest_windows=[BacktestWindow(train_range=date_range)],
                engines=[BacktestEngine.VECTOR],
            ))
            run = next(results.iter_backtests()).get_all_backtest_runs()[0]

        buys = [
            order for trade in run.trades for order in trade.orders
            if order.order_side == "BUY"
        ]
        self.assertEqual(len(buys), 1)
        self.assertEqual(buys[0].created_at, daily_close)
        self.assertEqual(buys[0].price, 150.0)