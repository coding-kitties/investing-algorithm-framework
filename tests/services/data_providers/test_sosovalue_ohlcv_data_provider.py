import json
import os
from datetime import datetime, timezone
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import polars as pl

from investing_algorithm_framework import (
    BacktestDateRange, DataSource, SoSoValueOHLCVDataProvider,
)
from investing_algorithm_framework.services.data_providers \
    .data_provider_service import DataProviderService
from investing_algorithm_framework.domain import OperationalException
from investing_algorithm_framework.infrastructure.data_providers import (
    get_default_ohlcv_data_providers,
)


def session(day):
    return datetime(2026, 5, day, tzinfo=timezone.utc)


def bar(day, **overrides):
    return {
        "trade_date": f"2026-05-{day:02}",
        "open": "13", "high": "17", "low": "12", "close": "14.25",
        "volume": "0", **overrides,
    }


def response(*rows, status=200, **overrides):
    payload = {"code": 0, "data": {"candles": rows}, **overrides}
    stream = BytesIO(json.dumps(payload).encode())
    stream.status = status
    return stream


def source(**options):
    return DataSource(**{
        "market": "SOSOVALUE", "symbol": "AAPL", "time_frame": "1d",
        "data_type": "OHLCV", **options,
    })


class TestSoSoValueOHLCVDataProvider(TestCase):
    def setUp(self):
        connection = patch(
            "investing_algorithm_framework.infrastructure"
            ".data_providers.sosovalue.HTTPSConnection"
        )
        self.host = connection.start()
        self.addCleanup(connection.stop)
        self.conn = self.host.return_value
        key = patch.dict(os.environ, {"SOSO_API_KEY": "fixture-secret"})
        key.start()
        self.addCleanup(key.stop)
        self.provider = SoSoValueOHLCVDataProvider()

    def test_opt_in_selection_is_offline(self):
        self.assertFalse(any(
            isinstance(provider, SoSoValueOHLCVDataProvider)
            for provider in get_default_ohlcv_data_providers()
        ))
        self.assertTrue(self.provider.has_data(source(symbol="SPY.US")))
        self.assertFalse(self.provider.has_data(source(market="YAHOO")))
        self.assertFalse(self.provider.has_data(source(symbol="BTC/USD")))
        self.assertFalse(self.provider.has_data(source(time_frame="1h")))
        self.host.assert_not_called()

    def test_final_sessions_and_inclusive_pagination(self):
        self.conn.getresponse.side_effect = [
            response(bar(5), bar(4), pagination={"next_cursor": "2026-05-06"}),
            response(bar(6), bar(7, provisional=True)),
        ]
        frame = self.provider.copy(source()).get_data(
            start_date=session(4), end_date=session(7)
        )
        self.assertEqual(frame["Datetime"].to_list(),
                         [session(4), session(5), session(6)])
        self.assertEqual(frame["Datetime"].dtype, pl.Datetime("us", "UTC"))
        self.assertEqual(frame.row(0)[1:], (13, 17, 12, 14.25, 0))
        self.host.assert_called_with("openapi.sosovalue.com", timeout=15)
        for call, start in zip(self.conn.request.call_args_list, (4, 6)):
            url = urlsplit(call.args[1])
            self.assertEqual(call.args[0], "GET")
            self.assertEqual(
                url.path, "/openapi/v3/instruments/AAPL.US/candles"
            )
            params = parse_qs(url.query)
            self.assertEqual(params["from"], [f"2026-05-{start:02}"])
            self.assertEqual(params["to"], ["2026-05-07"])
            self.assertEqual(params["adjust_scope"], ["split"])
            self.assertEqual(params["adjust"], ["back"])
            self.assertNotIn("fixture-secret", url.query)
            self.assertEqual(call.kwargs["headers"]["x-soso-api-key"],
                             "fixture-secret")
        self.assertEqual(self.conn.close.call_count, 2)

    def test_registered_provider_serves_a_backtest(self):
        self.conn.getresponse.return_value = response(
            bar(4), bar(5, close="16"), bar(6, close="15")
        )
        service = DataProviderService(default_data_providers=[self.provider])
        service.backtest_mode = True
        spec = source(pandas=True, warmup_window=2)
        dates = BacktestDateRange(start_date=session(4), end_date=session(6))
        index = service.data_provider_index
        selected = index.register_backtest_data_source(spec, dates)
        selected.prepare_backtest_data(dates.start_date, dates.end_date)
        data = service.get_ohlcv_data(
            symbol="AAPL", market="SOSOVALUE", date=session(5), pandas=True
        )
        self.assertEqual(data["Close"].tolist(), [14.25, 16.0])

    def test_backtest_cache_and_window(self):
        self.conn.getresponse.return_value = response(bar(4), bar(5), bar(6))
        with TemporaryDirectory() as path:
            spec = source(symbol="IBIT.US", storage_path=path)
            original = self.provider.copy(spec)
            original.prepare_backtest_data(session(4), session(6))
            os.environ.pop("SOSO_API_KEY")
            cached = self.provider.copy(spec)
            cached.prepare_backtest_data(session(4), session(6))
            rows = cached.get_backtest_data(session(5))
            self.assertEqual(
                rows["Datetime"].to_list(), [session(4), session(5)]
            )
            self.conn.request.assert_called_once()
            url = self.conn.request.call_args.args[1]
            self.assertIn("/IBIT.US/candles?", url)

    def test_no_key_or_unsupported_input_makes_no_request(self):
        for options in [{"symbol": "../a"}, {"time_frame": "1h"}, {}]:
            if not options:
                os.environ.pop("SOSO_API_KEY")
            with self.assertRaises(OperationalException):
                self.provider.copy(source(**options)).get_data(
                    start_date=session(4), end_date=session(6)
                )
        self.host.assert_not_called()

    def test_failures_do_not_return_partial_prices_or_expose_secrets(self):
        for page in [
            response(status=302), response(code=1, msg="fixture-secret"),
            response(bar(4), warnings=["fixture-secret"]),
            response(bar(4), bar(4)), response(bar(3)),
            response(bar(4, close="NaN")), response(bar(4, high="1")),
            response(bar(4, volume="-1")), response(bar(4, open=True)),
            response(bar(4), pagination={"has_more": True}),
            response(bar(4), pagination={"next_cursor": "2026-05-04"}),
            TimeoutError("fixture-secret"),
        ]:
            with self.subTest(page=page):
                self.conn.getresponse.side_effect = [page]
                with self.assertRaises(OperationalException) as caught:
                    self.provider.copy(source()).get_data(
                        start_date=session(4), end_date=session(6)
                    )
                self.assertNotIn("fixture-secret", str(caught.exception))

    def test_provisional_only_window_has_typed_empty_schema(self):
        self.conn.getresponse.return_value = response(bar(4, provisional=True))
        frame = self.provider.copy(source()).get_data(
            start_date=session(4), end_date=session(4)
        )
        self.assertTrue(frame.is_empty())
        self.assertEqual(frame.schema["Close"], pl.Float64)
