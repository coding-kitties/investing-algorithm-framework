import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

import polars as pl

from investing_algorithm_framework import (
    DataSource, HTTPDataProvider, JSONURLDataProvider,
)
from investing_algorithm_framework.domain import BacktestDateRange
from investing_algorithm_framework.domain.exceptions import (
    DataProviderValidationError,
)
from investing_algorithm_framework.infrastructure.data_providers import (
    base_url,
)
from investing_algorithm_framework.services.data_providers \
    .data_provider_service import DataProviderIndex, DataProviderService


MOCK_TARGET = (
    "investing_algorithm_framework.infrastructure.data_providers"
    ".base_url.urllib.request.urlopen"
)


class TestDataSourceFromJson(unittest.TestCase):
    """Tests for the DataSource.from_json() class method."""

    def test_from_json_creates_data_source(self):
        ds = DataSource.from_json(
            identifier="earnings",
            url="https://api.example.com/earnings.json",
            date_column="date",
            date_format="%Y-%m-%d",
        )
        self.assertEqual(ds.identifier, "earnings")
        self.assertEqual(ds.url, "https://api.example.com/earnings.json")
        self.assertEqual(ds.date_column, "date")
        self.assertEqual(ds.date_format, "%Y-%m-%d")
        self.assertEqual(
            ds.data_provider_identifier, "json_url_data_provider"
        )
        self.assertTrue(ds.cache)

    def test_from_json_defaults(self):
        ds = DataSource.from_json(
            identifier="test",
            url="https://example.com/test.json",
        )
        self.assertIsNone(ds.date_column)
        self.assertIsNone(ds.date_format)
        self.assertTrue(ds.cache)
        self.assertIsNone(ds.refresh_interval)
        self.assertIsNone(ds.pre_process)
        self.assertIsNone(ds.post_process)

    def test_from_json_accepts_headers(self):
        ds = DataSource.from_json(
            identifier="sentiment",
            url="https://api.example.com/sentiment",
            headers={"X-API-Key": "test-key"},
        )
        self.assertEqual(ds.headers, {"X-API-Key": "test-key"})


class TestJSONURLDataProvider(unittest.TestCase):
    """Tests for JSONURLDataProvider."""

    JSON_RECORDS = [
        {"date": "2024-01-01", "symbol": "BTC", "score": 0.8},
        {"date": "2024-01-02", "symbol": "BTC", "score": 0.6},
    ]

    def _mock_urlopen(self, data=None):
        if data is None:
            data = self.JSON_RECORDS
        response = MagicMock()
        response.read.return_value = json.dumps(data).encode("utf-8")
        response.__enter__ = lambda s: s
        response.__exit__ = MagicMock(return_value=False)
        return response

    def test_has_data_matches_json_url_data_source(self):
        provider = JSONURLDataProvider()
        ds = DataSource.from_json(
            identifier="test",
            url="https://example.com/test.json",
        )
        self.assertTrue(provider.has_data(ds))

    def test_has_data_rejects_non_json_url(self):
        provider = JSONURLDataProvider()
        ds = DataSource(
            identifier="test",
            data_type="OHLCV",
            symbol="BTC/EUR",
            market="BITVAVO",
        )
        self.assertFalse(provider.has_data(ds))

    def test_has_data_rejects_csv_provider(self):
        provider = JSONURLDataProvider()
        ds = DataSource.from_csv(
            identifier="test",
            url="https://example.com/test.csv",
        )
        self.assertFalse(provider.has_data(ds))

    @patch(MOCK_TARGET)
    def test_get_data_fetches_and_parses_json_records(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_urlopen()

        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            cache=False,
        )

        df = provider.get_data()
        self.assertIsInstance(df, pl.DataFrame)
        self.assertEqual(len(df), 2)
        self.assertIn("date", df.columns)
        self.assertIn("symbol", df.columns)
        self.assertIn("score", df.columns)

    @patch(MOCK_TARGET)
    def test_get_data_fetches_columnar_json(self, mock_urlopen):
        columnar = {
            "date": ["2024-01-01", "2024-01-02"],
            "symbol": ["BTC", "BTC"],
            "score": [0.8, 0.6],
        }
        mock_urlopen.return_value = self._mock_urlopen(columnar)

        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            cache=False,
        )

        df = provider.get_data()
        self.assertIsInstance(df, pl.DataFrame)
        self.assertEqual(len(df), 2)

    @patch(MOCK_TARGET)
    def test_get_data_sends_configured_headers(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_urlopen()

        provider = JSONURLDataProvider(
            url="https://api.example.com/sentiment",
            headers={"X-API-Key": "test-key"},
            cache=False,
        )

        provider.get_data()

        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.headers["X-api-key"], "test-key")
        self.assertEqual(
            request.headers["User-agent"],
            "investing-algorithm-framework"
        )

    def test_cache_path_includes_headers(self):
        provider_a = JSONURLDataProvider(
            url="https://api.example.com/sentiment",
            headers={"X-API-Key": "key-a"},
        )
        provider_b = JSONURLDataProvider(
            url="https://api.example.com/sentiment",
            headers={"X-API-Key": "key-b"},
        )

        self.assertNotEqual(
            provider_a._get_cache_path(),
            provider_b._get_cache_path()
        )

    @patch(MOCK_TARGET)
    def test_get_data_with_date_parsing(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_urlopen()

        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            date_column="date",
            date_format="%Y-%m-%d",
            cache=False,
        )

        df = provider.get_data()
        self.assertEqual(df["date"].dtype, pl.Datetime)

    @patch(MOCK_TARGET)
    def test_get_data_with_post_process(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_urlopen()

        def add_column(df):
            return df.with_columns(
                (pl.col("score") * 100).alias("score_pct")
            )

        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            post_process=add_column,
            cache=False,
        )

        df = provider.get_data()
        self.assertIn("score_pct", df.columns)

    @patch(MOCK_TARGET)
    def test_caching_does_not_refetch(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_urlopen()

        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            cache=True,
        )
        # Disable file-based cache to isolate in-memory caching
        provider._get_cache_path = lambda: None

        provider.get_data()
        self.assertEqual(mock_urlopen.call_count, 1)

        provider.get_data()
        self.assertEqual(mock_urlopen.call_count, 1)

    def test_copy_preserves_config(self):
        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            date_column="date",
            cache=True,
        )

        copied = provider.copy()
        self.assertEqual(copied._url, "https://example.com/data.json")
        self.assertEqual(copied._date_column, "date")
        self.assertIsInstance(copied, JSONURLDataProvider)

    def test_copy_with_data_source_overrides(self):
        provider = JSONURLDataProvider(
            url="https://example.com/default.json",
            headers={"X-API-Key": "default-key"},
        )

        ds = DataSource.from_json(
            identifier="test",
            url="https://example.com/override.json",
            date_column="my_date",
            headers={"X-API-Key": "override-key"},
        )

        copied = provider.copy(data_source=ds)
        self.assertEqual(
            copied._url, "https://example.com/override.json"
        )
        self.assertEqual(copied._date_column, "my_date")
        self.assertEqual(copied._headers, {"X-API-Key": "override-key"})

    def test_raises_on_missing_url(self):
        provider = JSONURLDataProvider(cache=False)
        with self.assertRaises(ValueError):
            provider.get_data()

    @patch(MOCK_TARGET)
    def test_prepare_backtest_data(self, mock_urlopen):
        mock_urlopen.return_value = self._mock_urlopen()

        provider = JSONURLDataProvider(
            url="https://example.com/data.json",
            cache=False,
        )

        from datetime import datetime, timezone
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 12, 31, tzinfo=timezone.utc)

        provider.prepare_backtest_data(start, end)
        self.assertIsNotNone(provider._cached_data)


class TestHTTPTemporalData(unittest.TestCase):
    NOW = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
    RECORDS = [
        {"date": "2026-12-08", "available_at": "2026-12-09T00:00:00Z",
         "value": 55},
        {"date": "2026-12-09", "available_at": "2026-12-10T00:00:00Z",
         "value": 58},
        {"date": "2026-12-11", "available_at": "2026-12-12T00:00:00Z",
         "value": 60},
    ]

    def setUp(self):
        clock = patch.object(HTTPDataProvider, "_now", return_value=self.NOW)
        clock.start()
        self.addCleanup(clock.stop)
        request = patch(MOCK_TARGET)
        self.urlopen = request.start()
        self.addCleanup(request.stop)
        self.urlopen.return_value.__enter__.return_value.read.return_value = (
            json.dumps(self.RECORDS).encode()
        )

    def provider(self, **settings):
        options = dict(
            url="https://example.com/sentiment",
            date_column="date",
            availability_column="available_at",
            expected_interval=timedelta(days=1),
            max_history_days=365,
        )
        options.update(settings)
        provider = JSONURLDataProvider(**options)
        provider._get_cache_path = lambda: None
        return provider

    @staticmethod
    def utc(day):
        return datetime(2026, 12, day, tzinfo=timezone.utc)

    def test_assetfeed_envelope_and_generated_availability(self):
        self.urlopen.return_value.__enter__.return_value.read.return_value = (
            json.dumps({
                "success": True,
                "data": {"series": [
                    {"date": "2026-12-08", "value": 55},
                    {"date": "2026-12-09", "value": 58},
                ]},
            }).encode()
        )
        source = DataSource.from_json_url(
            identifier="btc_sentiment",
            url="https://example.com/sentiment",
            date_column="date",
            availability_column="available_at",
            max_history_days=365,
            expected_interval=timedelta(days=1),
            missing_data_policy="report",
            pre_process=lambda text: json.dumps(
                json.loads(text)["data"]["series"]
            ),
            post_process=lambda frame: frame.with_columns(
                (pl.col("date") + pl.duration(days=1)).alias("available_at")
            ),
        )
        self.assertIs(base_url.BaseURLDataProvider, HTTPDataProvider)
        provider = JSONURLDataProvider().copy(source)
        provider._get_cache_path = lambda: None
        provider.prepare_backtest_data(self.utc(8), self.utc(11))
        frame = provider.get_backtest_data(
            backtest_index_date=self.utc(9) + timedelta(hours=12)
        )
        self.assertEqual(frame["value"].to_list(), [55])
        self.assertEqual(self.urlopen.call_count, 1)

    def test_live_and_event_slices_respect_publication_time(self):
        provider = self.provider()
        decision = datetime(
            2026, 12, 9, 2, tzinfo=timezone(timedelta(hours=2))
        )
        for get_data, arguments in (
            (provider.get_data, {"date": decision}),
            (provider.get_backtest_data, {"backtest_index_date": decision}),
        ):
            with self.subTest(method=get_data.__name__):
                frame = get_data(**arguments)
                self.assertEqual(frame["value"].to_list(), [55])
        self.assertEqual(provider.get_data()["value"].to_list(), [55, 58])

    def test_vector_range_uses_observation_start_and_publication_end(self):
        provider = self.provider()
        frame = provider.get_backtest_data(
            backtest_start_date=self.utc(9),
            backtest_end_date=self.utc(10),
        )
        self.assertEqual(frame["value"].to_list(), [58])
        self.assertIn("available_at", frame.columns)
        self.assertEqual(
            provider.get_number_of_data_points(self.utc(9), self.utc(10)), 1
        )

    def test_temporal_range_without_availability_uses_observation_time(self):
        provider = self.provider(availability_column=None)
        frame = provider.get_backtest_data(
            backtest_start_date=self.utc(9),
            backtest_end_date=self.utc(10),
        )
        self.assertEqual(frame["value"].to_list(), [58])

    def test_csv_and_typed_parquet_share_temporal_slicing(self):
        from investing_algorithm_framework import (
            CSVURLDataProvider, ParquetURLDataProvider,
        )
        from io import BytesIO

        frame = pl.DataFrame(self.RECORDS)
        parquet = BytesIO()
        frame.with_columns(
            pl.col("date").str.to_date(),
            pl.col("available_at").str.to_datetime(time_zone="UTC"),
        ).write_parquet(parquet)
        for provider_type, raw in (
            (CSVURLDataProvider, frame.write_csv().encode()),
            (ParquetURLDataProvider, parquet.getvalue()),
        ):
            with self.subTest(format=provider_type.__name__):
                response = self.urlopen.return_value.__enter__.return_value
                response.read.return_value = raw
                provider = provider_type(
                    url="https://example.com/data",
                    date_column="date",
                    availability_column="available_at",
                    cache=False,
                )
                result = provider.get_backtest_data(
                    backtest_index_date=self.utc(9),
                )
                self.assertEqual(result["value"].to_list(), [55])

    def test_history_validation_covers_all_request_paths_before_fetch(self):
        provider = self.provider()
        old = self.NOW - timedelta(days=366)
        calls = [
            lambda: provider.prepare_backtest_data(old, self.utc(10)),
            lambda: provider.get_data(start_date=old),
            lambda: provider.get_backtest_data(
                backtest_index_date=self.utc(10), backtest_start_date=old
            ),
            lambda: provider.get_backtest_data(backtest_index_date=old),
            lambda: provider.get_number_of_data_points(old, self.utc(10)),
            lambda: provider.get_missing_data_dates(old, self.utc(10)),
            lambda: provider.get_data(end_date=self.utc(12)),
        ]
        for call in calls:
            with self.subTest(call=call):
                with self.assertRaisesRegex(
                    DataProviderValidationError, "365 days"
                ):
                    call()
        self.urlopen.assert_not_called()
        earliest = self.NOW.replace(hour=0) - timedelta(days=364)
        provider.validate_date_range(earliest, self.utc(11))

    def test_framework_registration_reports_history_limit_and_warmup(self):
        index = DataProviderIndex([JSONURLDataProvider()])
        earliest = self.NOW.replace(hour=0) - timedelta(days=364)
        for source in (
            DataSource.from_json(
                identifier="old", url="https://example.com/data",
                date_column="date", max_history_days=365,
            ),
            DataSource(
                identifier="warmup", url="https://example.com/data",
                data_type="CUSTOM",
                data_provider_identifier="json_url_data_provider",
                date_column="date", max_history_days=365,
                warmup_window=2, time_frame="1d",
            ),
        ):
            start = earliest - timedelta(days=1) \
                if source.identifier == "old" else earliest
            with self.subTest(source=source.identifier):
                with self.assertRaisesRegex(
                    DataProviderValidationError, "365 days"
                ):
                    index.register_backtest_data_source(
                        source, BacktestDateRange(start, self.utc(11))
                    )
        self.urlopen.assert_not_called()

    def test_missing_dates_report_gaps_without_filling_or_current_day(self):
        provider = self.provider()
        missing = provider.get_missing_data_dates(self.utc(8), self.utc(11))
        self.assertEqual(missing, [self.utc(10)])
        self.assertEqual(
            provider.get_data(start_date=self.utc(8))["value"].to_list(),
            [55, 58],
        )

    def test_window_validator_gets_utc_bounds_before_reading_cached_data(self):
        earliest = self.utc(8)
        validate = MagicMock()

        def check(start, end):
            if any(bound < earliest for bound in (start, end) if bound):
                raise DataProviderValidationError("Outside the stock archive")

        validate.side_effect = check
        provider = JSONURLDataProvider().copy(DataSource.from_json_url(
            identifier="stock", url="https://example.com/stock",
            validate_window=validate,
        ))
        provider._get_cache_path = lambda: None
        provider.get_data()
        validate.assert_not_called()
        decision = datetime(
            2026, 12, 9, 2, tzinfo=timezone(timedelta(hours=2))
        )
        provider.get_data(date=decision)
        start, end = validate.call_args.args
        self.assertEqual((start, end), (self.utc(9), self.utc(9)))
        self.assertIs(start.tzinfo, timezone.utc)
        self.assertIs(end.tzinfo, timezone.utc)

        with self.assertRaisesRegex(
            DataProviderValidationError, "Outside the stock archive"
        ):
            provider.get_data(start_date=datetime(2026, 12, 7))
        validate.assert_called_with(self.utc(7), None)
        self.urlopen.assert_called_once()

    def test_window_validator_rejects_warmup_during_registration(self):
        validate = MagicMock(side_effect=DataProviderValidationError(
            "The archive starts after the required warm-up"
        ))
        source = DataSource(
            identifier="stock", data_type="CUSTOM",
            data_provider_identifier="json_url_data_provider",
            url="https://example.com/stock", time_frame="1d",
            warmup_window=2, validate_window=validate,
        )
        index = DataProviderIndex([JSONURLDataProvider()])
        with self.assertRaisesRegex(DataProviderValidationError, "warm-up"):
            index.register_backtest_data_source(
                source, BacktestDateRange(self.utc(10), self.utc(11))
            )
        validate.assert_called_once_with(self.utc(8), self.utc(11))
        self.urlopen.assert_not_called()

    def test_strict_gaps_respect_decision_time(self):
        provider = self.provider(missing_data_policy="raise")
        # December 10 is still in progress at this decision time.
        provider.get_backtest_data(
            backtest_start_date=self.utc(8),
            backtest_index_date=self.utc(10) + timedelta(hours=12),
        )
        with self.assertRaisesRegex(
            DataProviderValidationError, "2026-12-10"
        ):
            provider.get_backtest_data(
                backtest_start_date=self.utc(8),
                backtest_index_date=self.utc(11),
            )
        with self.assertRaises(DataProviderValidationError):
            provider.get_data(start_date=self.utc(8))

    def test_service_does_not_swallow_strict_gap_errors(self):
        source = DataSource.from_json(
            identifier="sentiment", url="https://example.com/sentiment"
        )
        for show_progress in (False, True):
            with self.subTest(show_progress=show_progress):
                provider = self.provider(missing_data_policy="raise")
                service = DataProviderService()
                service.data_provider_index.data_providers_lookup[source] = (
                    provider
                )
                with self.assertRaisesRegex(
                    DataProviderValidationError, "missing observations"
                ):
                    service.prepare_backtest_data(
                        BacktestDateRange(self.utc(8), self.utc(11)),
                        show_progress=show_progress,
                    )

    def test_invalid_ranges_and_timestamp_columns_raise(self):
        provider = self.provider()
        with self.assertRaisesRegex(DataProviderValidationError, "start_date"):
            provider.get_data(start_date=self.utc(10), end_date=self.utc(8))
        for availability in ("not-a-date", None):
            response = self.urlopen.return_value.__enter__.return_value
            response.read.return_value = (
                json.dumps([{
                    "date": "2026-12-08", "available_at": availability,
                }]).encode()
            )
            with self.subTest(availability=availability):
                with self.assertRaises(DataProviderValidationError):
                    self.provider().get_data()
        with self.assertRaisesRegex(
            DataProviderValidationError, "missing configured column"
        ):
            self.provider(availability_column="unknown").get_data()

    def test_temporal_json_cache_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "sentiment.json")
            for attempt in range(2):
                provider = self.provider()
                provider._get_cache_path = lambda: path
                frame = provider.get_data(date=self.utc(10))
                self.assertEqual(frame["value"].to_list(), [55, 58])
            self.assertEqual(self.urlopen.call_count, 1)

    def test_all_url_factories_copy_temporal_settings(self):
        from investing_algorithm_framework import (
            CSVURLDataProvider, ParquetURLDataProvider,
        )
        for factory, provider_type in (
            (DataSource.from_json_url, JSONURLDataProvider),
            (DataSource.from_csv_url, CSVURLDataProvider),
            (DataSource.from_parquet_url, ParquetURLDataProvider),
        ):
            with self.subTest(factory=factory.__name__):
                source = factory(
                    identifier="daily", url="https://example.com/data",
                    date_column="date", availability_column="available_at",
                    max_history_days=365, expected_interval=timedelta(days=1),
                    missing_data_policy="raise",
                )
                provider = provider_type().copy(source)
                provider._get_cache_path = lambda: None
                # All format providers run the shared window validator.
                with self.assertRaisesRegex(
                    DataProviderValidationError, "365 days"
                ):
                    provider.get_data(
                        start_date=self.NOW - timedelta(days=366)
                    )

    def test_invalid_temporal_settings_are_rejected(self):
        for settings in (
            {"max_history_days": 0},
            {"max_history_days": True},
            {"expected_interval": timedelta(0)},
            {"missing_data_policy": "fill"},
            {"missing_data_policy": "raise", "expected_interval": None},
            {"date_column": None},
        ):
            with self.subTest(settings=settings):
                with self.assertRaises(ValueError):
                    self.provider(**settings)


if __name__ == "__main__":
    unittest.main()
