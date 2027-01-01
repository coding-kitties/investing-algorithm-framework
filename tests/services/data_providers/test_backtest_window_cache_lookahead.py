from datetime import datetime, timedelta, timezone
import tempfile
from unittest import TestCase
from unittest.mock import patch

import pandas as pd
import polars as pl

from investing_algorithm_framework import (
    CCXTOHLCVDataProvider,
    CSVOHLCVDataProvider,
    DataSource,
    PandasOHLCVDataProvider,
)
from investing_algorithm_framework.domain import OperationalException
from investing_algorithm_framework.services import (
    ConfigurationService,
    DataProviderService,
)


def _daily_frame(num_days: int = 7) -> pd.DataFrame:
    dates = [
        datetime(2024, 1, 1, tzinfo=timezone.utc)
        + timedelta(days=offset)
        for offset in range(num_days)
    ]
    return pd.DataFrame(
        {
            "Datetime": dates,
            "Open": [100.0 + i for i in range(num_days)],
            "High": [105.0 + i for i in range(num_days)],
            "Low": [95.0 + i for i in range(num_days)],
            "Close": [102.0 + i for i in range(num_days)],
            "Volume": [1000.0 + i for i in range(num_days)],
        }
    )


class TestBacktestWindowCacheLookahead(TestCase):

    def _make_csv_provider(self, tmp_dir, pandas=False):
        csv_path = f"{tmp_dir}/btc_1d.csv"
        frame = _daily_frame()
        pl.from_pandas(frame).with_columns(
            pl.col("Datetime").dt.strftime("%Y-%m-%d %H:%M:%S")
        ).write_csv(csv_path)
        return CSVOHLCVDataProvider(
            storage_path=csv_path,
            symbol="BTC/EUR",
            time_frame="1d",
            market="BINANCE",
            warmup_window=2,
            pandas=pandas,
        )

    def _make_pandas_provider(self, pandas=False):
        return PandasOHLCVDataProvider(
            dataframe=_daily_frame(),
            symbol="BTC/EUR",
            time_frame="1d",
            market="BINANCE",
            warmup_window=2,
            pandas=pandas,
        )

    def _make_ccxt_provider(self, tmp_dir, pandas=False):
        provider = CCXTOHLCVDataProvider(
            symbol="BTC/EUR",
            time_frame="1d",
            market="BINANCE",
            warmup_window=2,
            storage_directory=tmp_dir,
            pandas=pandas,
        )
        frame = pl.from_pandas(_daily_frame()).with_columns(
            pl.col("Datetime").cast(pl.Datetime("ms", "UTC"))
        )
        provider._write_canonical_file(
            tmp_dir, "BTC/EUR", "BINANCE", "1d", frame
        )
        return provider

    def test_window_cache_fallback_never_returns_future_bars(self):
        start = datetime(2024, 1, 3, tzinfo=timezone.utc)
        end = datetime(2024, 1, 7, tzinfo=timezone.utc)
        between = datetime(2024, 1, 5, tzinfo=timezone.utc)
        expected_last = datetime(2024, 1, 4, 0, 0, tzinfo=timezone.utc)

        with tempfile.TemporaryDirectory() as tmp_dir:
            providers = [
                ("csv", self._make_csv_provider(tmp_dir)),
                ("pandas", self._make_pandas_provider()),
                ("ccxt", self._make_ccxt_provider(tmp_dir)),
            ]
            for name, provider in providers:
                with self.subTest(provider=name):
                    with patch.object(
                        CCXTOHLCVDataProvider,
                        "get_ohlcv",
                        side_effect=AssertionError("Unexpected download"),
                    ):
                        provider.prepare_backtest_data(start, end)
                    del provider.window_cache[between]
                    with self.assertRaises(OperationalException):
                        provider.get_backtest_data(
                            backtest_index_date=end + timedelta(days=1)
                        )
                    result = provider.get_backtest_data(
                        backtest_index_date=between
                    )
                    max_dt = result["Datetime"].max()
                    self.assertEqual(max_dt, expected_last)
                    self.assertLessEqual(max_dt, between)

    def test_window_cache_query_before_start_raises_instead_of_future(self):
        start = datetime(2024, 1, 3, tzinfo=timezone.utc)
        end = datetime(2024, 1, 7, tzinfo=timezone.utc)
        before = datetime(2024, 1, 2, 12, 0, tzinfo=timezone.utc)

        with tempfile.TemporaryDirectory() as tmp_dir:
            providers = [
                ("csv", self._make_csv_provider(tmp_dir)),
                ("pandas", self._make_pandas_provider()),
                ("ccxt", self._make_ccxt_provider(tmp_dir)),
            ]
            for name, provider in providers:
                with self.subTest(provider=name):
                    provider.prepare_backtest_data(start, end)
                    with self.assertRaises(OperationalException):
                        provider.get_backtest_data(backtest_index_date=before)

    def test_data_provider_service_get_ohlcv_data_in_backtest_mode(self):
        start = datetime(2024, 1, 3, tzinfo=timezone.utc)
        end = datetime(2024, 1, 7, tzinfo=timezone.utc)
        between = datetime(2024, 1, 5, tzinfo=timezone.utc)
        expected_last = datetime(2024, 1, 4, 0, 0, tzinfo=timezone.utc)
        date_range = type(
            "Range", (), {"start_date": start, "end_date": end}
        )()

        with tempfile.TemporaryDirectory() as tmp_dir:
            for name, provider in (
                ("csv", self._make_csv_provider(tmp_dir, pandas=True)),
                ("pandas", self._make_pandas_provider(pandas=True)),
                ("ccxt", self._make_ccxt_provider(tmp_dir, pandas=True)),
            ):
                with self.subTest(provider=name):
                    service = DataProviderService(
                        configuration_service=ConfigurationService()
                    )
                    source = DataSource(
                        symbol="BTC/EUR",
                        time_frame="1d",
                        market="BINANCE",
                        data_type="OHLCV",
                        warmup_window=2,
                        pandas=True,
                    )
                    service.add_data_provider(provider)
                    service.index_backtest_data_providers(
                        [source],
                        backtest_date_range=date_range,
                        show_progress=False,
                    )
                    service.prepare_backtest_data(
                        date_range,
                        show_progress=False,
                    )
                    index = service.data_provider_index
                    prepared = index.get_ohlcv_data_provider(
                        symbol="BTC/EUR", market="BINANCE", time_frame=None
                    )
                    del prepared.window_cache[between]
                    df = service.get_ohlcv_data(
                        symbol="BTC/EUR",
                        market="BINANCE",
                        date=between,
                        pandas=True,
                    )
                    self.assertIsInstance(df, pd.DataFrame)
                    self.assertLessEqual(df.index.max(), between)
                    self.assertEqual(df.index.max(), expected_last)
