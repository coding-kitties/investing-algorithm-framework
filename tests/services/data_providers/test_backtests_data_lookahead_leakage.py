"""
Regression tests for OHLCV lookahead in backtest strategy reads (#666).

The fixture contains daily BTC/EUR candles opening at midnight UTC from
January 1 through January 20, 2024, with January 8 deliberately missing.
We register a real PandasOHLCVDataProvider, prepare it for January 10
through January 15, and read through DataProviderService.get_backtest_data
with a five-candle lookback. Each case compares the exact returned candle
open timestamps, in order, for both Pandas and Polars output.

A daily candle's timestamp marks its open. Its final OHLCV values are
only available at midnight the following day. We check three cutoffs:

* January 10 at 00:00: the January 10 candle has just opened, so the
    result contains January 4, 5, 6, 7, and 9. Reaching back to January 4
    verifies that the missing January 8 bar does not shorten the lookback.
* January 11 at 23:59:59: there is no cache key at this timestamp. The
    result must contain January 5, 6, 7, 9, and 10. Selecting the next
    cached window could expose the unfinished January 11 candle or the
    not-yet-open January 12 candle.
* January 12 at 00:00: the January 11 candle has just closed, so the
    result contains January 6, 7, 9, 10, and 11, but not January 12.

Separate cases verify that explicit date bounds restrict timestamped
reads, that evaluating before the first candle closes returns no rows,
and that a bulk read without an evaluation timestamp still includes both
endpoints of the requested historical range.
"""
from unittest import TestCase

import pandas as pd

from investing_algorithm_framework import DataSource, PandasOHLCVDataProvider
from investing_algorithm_framework.services.data_providers \
    .data_provider_service import DataProviderService


class TestBacktestCompletedOHLCVCandles(TestCase):
    def setUp(self):
        self.days = pd.date_range("2024-01-01", periods=20, tz="UTC")
        self.frame = pd.DataFrame({
            name: range(20) for name in (
                "Open", "High", "Low", "Close", "Volume",
            )
        }, index=self.days.rename("Datetime")).drop(self.days[7])

    def _assert_candle_dates(self, expected, **read_args):
        for pandas in (True, False):
            with self.subTest(pandas=pandas):
                source = DataSource(
                    symbol="BTC/EUR", market="BITVAVO", data_type="ohlcv",
                    time_frame="1d", warmup_window=5, pandas=pandas,
                )
                provider = PandasOHLCVDataProvider(
                    self.frame, "BTC/EUR", "1d", "BITVAVO",
                    warmup_window=5, pandas=pandas,
                )
                service = DataProviderService()
                selected = service.register_data_provider(source, provider)
                selected.prepare_backtest_data(self.days[9], self.days[14])
                data = service.get_backtest_data(source, **read_args)
                dates = data.index if pandas else data["Datetime"]
                self.assertEqual(list(dates), list(expected))

    def test_trailing_lookback_excludes_unfinished_candles_at_and_between_closes(self):
        days = self.days
        for as_of, expected in (
            (days[9], days[[3, 4, 5, 6, 8]]),
            (days[11] - pd.Timedelta(seconds=1), days[[4, 5, 6, 8, 9]]),
            (days[11], days[[5, 6, 8, 9, 10]]),
        ):
            with self.subTest(as_of=as_of):
                self._assert_candle_dates(expected, backtest_index_date=as_of)

    def test_timestamped_read_respects_explicit_date_bounds(self):
        days = self.days
        self._assert_candle_dates(
            days[8:10], backtest_index_date=days[11],
            start_date=days[8], end_date=days[9],
        )

    def test_read_before_the_first_candle_closes_returns_empty_history(self):
        self._assert_candle_dates([], backtest_index_date=self.days[0])

    def test_backtest_quote_only_knows_the_open_of_an_unfinished_bar(self):
        day = self.days[9]
        self.frame.loc[day] = [347, 390, 320, 380, 500]
        for pandas in (True, False):
            source = DataSource(
                symbol="BTC/EUR", market="BITVAVO", data_type="ohlcv",
                time_frame="1d", warmup_window=5, pandas=pandas,
            )
            service = DataProviderService()
            service.backtest_mode = True
            provider = PandasOHLCVDataProvider(
                self.frame, "BTC/EUR", "1d", "BITVAVO",
                warmup_window=5, pandas=pandas,
            )
            index = service.data_provider_index
            selected = index.register_data_source_and_backtest_data_provider(
                source, provider,
            )
            selected.prepare_backtest_data(day, self.days[14])
            for date in (day, day + pd.Timedelta(hours=12)):
                with self.subTest(pandas=pandas, date=date):
                    quote = service.get_ticker_data("BTC/EUR", "BITVAVO", date)
                    self.assertEqual(quote["datetime"], day)
                    for field in ("bid", "ask", "open", "high", "low", "close"):
                        self.assertEqual(quote[field], 347)
                    self.assertEqual(quote["volume"], 0)

    def test_bulk_read_keeps_the_inclusive_date_range(self):
        days = self.days
        self._assert_candle_dates(
            days[9:12], start_date=days[9], end_date=days[11],
        )