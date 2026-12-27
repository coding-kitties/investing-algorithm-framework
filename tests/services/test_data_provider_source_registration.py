"""Named native-timeframe frames and execution marks must stay separate."""
from unittest import TestCase
from unittest.mock import Mock, patch
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from investing_algorithm_framework import (
    BacktestDateRange, CSVOHLCVDataProvider, DataSource,
    PandasOHLCVDataProvider,
)
from investing_algorithm_framework.domain.exceptions import (
    DataProviderValidationError,
)
from investing_algorithm_framework.services.data_providers \
    .data_provider_service import DataProviderService


class FrameProvider:
    priority = 0

    def __init__(self, source, frame):
        self.source = source
        self.time_frame = source.time_frame
        self.frame = frame

    def has_data(self, source, **kwargs):
        return source == self.source

    def copy(self, source):
        return self

    def get_backtest_data(self, **kwargs):
        return self.frame


class TestDataProviderSourceRegistration(TestCase):
    def test_point_in_time_ohlcv_only_includes_closed_candles(self):
        days = pd.date_range("2024-01-01", periods=20, tz="UTC")
        frame = pd.DataFrame({
            name: range(20) for name in (
                "Open", "High", "Low", "Close", "Volume",
            )
        }, index=days.rename("Datetime")).drop(days[7])
        for pandas in (True, False):
            with self.subTest(pandas=pandas):
                source = DataSource(
                    symbol="BTC/EUR", market="BITVAVO", data_type="ohlcv",
                    time_frame="1d", warmup_window=5, pandas=pandas,
                )
                provider = PandasOHLCVDataProvider(
                    frame, "BTC/EUR", "1d", "BITVAVO",
                    warmup_window=5, pandas=pandas,
                )
                service = DataProviderService()
                selected = service.register_data_provider(source, provider)
                selected.prepare_backtest_data(days[9], days[14])
                for as_of, expected in (
                    (days[9], list(days[[3, 4, 5, 6, 8]])),
                    (days[11] - pd.Timedelta(seconds=1),
                     list(days[[4, 5, 6, 8, 9]])),
                    (days[11], list(days[[5, 6, 8, 9, 10]])),
                ):
                    with self.subTest(as_of=as_of):
                        data = service.get_backtest_data(source, as_of)
                        dates = data.index if pandas else data["Datetime"]
                        self.assertEqual(list(dates), expected)

                data = service.get_backtest_data(
                    source, days[11], start_date=days[8], end_date=days[9],
                )
                dates = data.index if pandas else data["Datetime"]
                self.assertEqual(list(dates), list(days[8:10]))

                data = service.get_backtest_data(source, days[0])
                self.assertEqual(len(data), 0)

                data = service.get_backtest_data(
                    source, start_date=days[9], end_date=days[11],
                )
                dates = data.index if pandas else data["Datetime"]
                self.assertEqual(list(dates), list(days[9:12]))

    def test_non_http_source_can_reject_backtests_and_live_reads(self):
        earliest = datetime(2025, 1, 1, tzinfo=timezone.utc)
        end = datetime(2025, 1, 2, tzinfo=timezone.utc)
        old = datetime(2024, 12, 31, tzinfo=timezone.utc)
        index = pd.DatetimeIndex([earliest, end], name="Datetime")
        frame = pd.DataFrame({
            name: [1., 2.] for name in (
                "Open", "High", "Low", "Close", "Volume",
            )
        }, index=index)
        provider = PandasOHLCVDataProvider(frame, "ACME", "1d", "ARCHIVE")
        default = Mock()
        provider.window_validator = default

        def check(start, end):
            if start is not None and start < earliest:
                raise DataProviderValidationError("Outside the stock archive")

        source = DataSource(
            identifier="acme", symbol="ACME", market="ARCHIVE",
            data_type="ohlcv", time_frame="1d", validate_window=check,
        )
        service = DataProviderService()
        selected = service.register_data_provider(source, provider)
        with patch.object(selected, "get_data") as read:
            with self.assertRaisesRegex(
                DataProviderValidationError, "Outside the stock archive"
            ):
                service.get_data(source, date=old)
            read.assert_not_called()
        with self.assertRaisesRegex(
            DataProviderValidationError, "Outside the stock archive"
        ):
            service.prepare_backtest_data(
                BacktestDateRange(old, end), show_progress=False,
            )
        default.assert_not_called()

    def test_equal_timeframe_reregistration_refreshes_execution_marks(self):
        source = DataSource(
            symbol="ASSET0/EUR", market="BITVAVO", data_type="ohlcv",
            time_frame="1h", pandas=True, identifier="asset0_price",
        )
        frames = [
            pd.DataFrame(
                {"Close": prices},
                index=pd.date_range(
                    date, periods=2, freq="h", tz="UTC",
                ),
            )
            for date, prices in (
                ("2025-01-01", [100., 101.]),
                ("2025-01-02", [200., 201.]),
            )
        ]
        for registration in ("register", "backtest", "explicit"):
            with self.subTest(registration=registration):
                service = DataProviderService()
                service.backtest_mode = True
                index = service.data_provider_index
                for frame in frames:
                    provider = FrameProvider(source, frame)
                    index.data_providers = [provider]
                    date_range = BacktestDateRange(
                        start_date=frame.index[0].to_pydatetime(),
                        end_date=frame.index[-1].to_pydatetime(),
                    )
                    if registration == "register":
                        index.register(source)
                    elif registration == "backtest":
                        index.register_backtest_data_source(source, date_range)
                    else:
                        index.register_data_source_and_backtest_data_provider(
                            source, provider,
                        )
                    data = service.get_vectorized_backtest_data(
                        [source], date_range.start_date, date_range.end_date,
                    )
                    self.assertIs(data["asset0_price"], frame)
                    for market in (None, "BITVAVO"):
                        self.assertIs(service.get_ohlcv_data(
                            symbol="ASSET0/EUR", market=market, pandas=True,
                        ), frame)
                    self.assertIs(service.get_ohlcv_data(
                        symbol="ASSET0/EUR", market="BITVAVO",
                        time_frame="1h", pandas=True,
                    ), frame)

    def test_csv_windows_prepare_the_provider_used_for_execution_marks(self):
        dates = pd.date_range(
            "2025-01-01", periods=10, freq="h", tz="UTC",
        )
        values = list(map(float, range(10)))
        frame = pd.DataFrame({
            "Datetime": dates.strftime("%Y-%m-%dT%H:%M:%S.%f%z"),
            "Open": values, "High": values, "Low": values,
            "Close": values, "Volume": [1.] * 10,
        })
        source = DataSource(
            symbol="ASSET0/EUR", market="BITVAVO", data_type="ohlcv",
            time_frame="1h", warmup_window=2, identifier="asset0_price",
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "prices.csv"
            frame.to_csv(path, index=False)
            provider = CSVOHLCVDataProvider(
                storage_path=str(path), symbol="ASSET0/EUR",
                market="BITVAVO", time_frame="1h", warmup_window=2,
            )
            service = DataProviderService(default_data_providers=[provider])
            service.backtest_mode = True
            for start, end in ((2, 4), (5, 7)):
                date_range = BacktestDateRange(
                    start_date=dates[start].to_pydatetime(),
                    end_date=dates[end].to_pydatetime(),
                )
                selected = (
                    service.data_provider_index.register_backtest_data_source(
                        source, date_range,
                    )
                )
                selected.prepare_backtest_data(
                    date_range.start_date, date_range.end_date,
                )
                for market in (None, "BITVAVO"):
                    actual = service.get_ohlcv_data(
                        symbol="ASSET0/EUR", market=market,
                        date=date_range.end_date, pandas=True,
                    )
                    self.assertEqual(actual["Close"].iloc[-1], values[end])

    def test_native_frames_and_finest_marks_in_all_registration_paths(self):
        sources = [
            DataSource(
                symbol="ASSET0/EUR", market="BITVAVO", data_type="ohlcv",
                time_frame=time_frame, pandas=True, identifier=identifier,
            )
            for time_frame, identifier in (
                ("1h", "asset0_price"), ("4h", "asset0_z_score"),
            )
        ]
        frames = [
            pd.DataFrame(
                {"Close": prices},
                index=pd.date_range(
                    "2025-01-01", periods=len(prices), freq=freq, tz="UTC",
                ),
            )
            for freq, prices in (
                ("h", [100., 99., 98., 97., 96.]),
                ("4h", [200., 190.]),
            )
        ]
        date_range = BacktestDateRange(
            start_date=frames[0].index[0].to_pydatetime(),
            end_date=frames[0].index[-1].to_pydatetime(),
        )
        for registration in ("register", "backtest", "explicit"):
            for order in ((0, 1), (1, 0)):
                with self.subTest(registration=registration, order=order):
                    providers = [
                        FrameProvider(source, frame)
                        for source, frame in zip(sources, frames)
                    ]
                    service = DataProviderService(
                        default_data_providers=providers,
                    )
                    service.backtest_mode = True
                    index = service.data_provider_index
                    register_explicit = (
                        index.register_data_source_and_backtest_data_provider
                    )
                    for number in order:
                        source = sources[number]
                        if registration == "register":
                            index.register(source)
                        elif registration == "backtest":
                            index.register_backtest_data_source(
                                source, date_range,
                            )
                        else:
                            register_explicit(
                                source, providers[number],
                            )
                    data = service.get_vectorized_backtest_data(
                        sources, date_range.start_date, date_range.end_date,
                    )
                    self.assertEqual(
                        set(data), {"asset0_price", "asset0_z_score"},
                    )
                    self.assertIs(data["asset0_price"], frames[0])
                    self.assertIs(data["asset0_z_score"], frames[1])
                    for market in (None, "BITVAVO"):
                        self.assertIs(service.get_ohlcv_data(
                            symbol="ASSET0/EUR", market=market, pandas=True,
                        ), frames[0])
                    for number, timeframe in enumerate(("1h", "4h")):
                        self.assertIs(service.get_ohlcv_data(
                            symbol="ASSET0/EUR", market="BITVAVO",
                            time_frame=timeframe, pandas=True,
                        ), frames[number])
