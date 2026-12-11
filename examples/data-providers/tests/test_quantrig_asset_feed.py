import io
import json
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from quantrig_asset_feed import (
    AssetFeedClient,
    AssetFeedDataProvider,
    AssetFeedError,
)
from quantrig_asset_feed._framework import DataSource, OperationalException

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
TODAY = NOW.date()
FEEDS = {
    "btc_mentions": {"symbol": "BTC", "kind": "mentions"},
    "btc_mood": {"symbol": "btc", "kind": "index"},
    "eth_mentions": {"symbol": "ETH", "kind": "mentions"},
}


def utc(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


class FakeClient:
    """Answers like AssetFeed: the last 365 days, today included."""

    def __init__(self, gaps=()):
        self.calls = []
        self.gaps = set(gaps)

    def get_series(self, coin, kind, days=365):
        self.calls.append((coin, kind, days))
        points = []

        for offset in range(days - 1, -1, -1):
            day = TODAY - timedelta(days=offset)

            if day not in self.gaps:
                points.append((day, float(day.toordinal() - 700000)))

        return points


def make_source(identifier="btc_mentions", symbol="BTC", **kwargs):
    return DataSource(
        identifier=identifier,
        data_provider_identifier="asset_feed",
        data_type="CUSTOM",
        symbol=symbol,
        **kwargs,
    )


def make_provider(client=None, **kwargs):
    client = client or FakeClient()
    provider = AssetFeedDataProvider(
        feeds=FEEDS, client=client, clock=lambda: NOW, **kwargs
    )
    return provider, client


class TestHasData(unittest.TestCase):

    def setUp(self):
        self.provider, _ = make_provider()

    def test_matches_a_configured_feed(self):
        self.assertTrue(self.provider.has_data(make_source()))

    def test_matches_symbol_in_any_case(self):
        source = make_source("btc_mood", symbol="BTC")
        self.assertTrue(self.provider.has_data(source))

    def test_rejects_other_provider_identifier(self):
        source = DataSource(
            identifier="btc_mentions",
            data_provider_identifier="other",
            data_type="CUSTOM",
            symbol="BTC",
        )
        self.assertFalse(self.provider.has_data(source))

    def test_rejects_unknown_feed(self):
        self.assertFalse(self.provider.has_data(make_source("doge")))

    def test_rejects_symbol_of_another_feed(self):
        source = make_source("btc_mentions", symbol="ETH")
        self.assertFalse(self.provider.has_data(source))

    def test_rejects_other_data_type(self):
        source = DataSource(
            identifier="btc_mentions",
            data_provider_identifier="asset_feed",
            data_type="OHLCV",
            symbol="BTC",
            market="BITVAVO",
            time_frame="1d",
        )
        self.assertFalse(self.provider.has_data(source))

    def test_accepts_a_period_inside_the_history(self):
        self.assertTrue(
            self.provider.has_data(
                make_source(),
                start_date=utc(2025, 12, 12),
                end_date=utc(2026, 12, 10),
            )
        )

    def test_rejects_a_period_that_starts_before_the_history(self):
        self.assertFalse(
            self.provider.has_data(
                make_source(),
                start_date=utc(2025, 12, 11),
                end_date=utc(2026, 12, 10),
            )
        )

    def test_rejects_a_period_that_ends_in_the_future(self):
        self.assertFalse(
            self.provider.has_data(
                make_source(),
                start_date=utc(2026, 11, 1),
                end_date=utc(2026, 12, 12),
            )
        )


class TestConfiguration(unittest.TestCase):

    def test_a_feed_needs_a_known_kind(self):
        with self.assertRaises(OperationalException):
            AssetFeedDataProvider(
                feeds={"x": {"symbol": "BTC", "kind": "price"}},
                client=FakeClient(),
            )

    def test_a_feed_needs_a_symbol(self):
        with self.assertRaises(OperationalException):
            AssetFeedDataProvider(
                feeds={"x": {"kind": "mentions"}}, client=FakeClient()
            )

    def test_an_api_key_is_required_without_a_client(self):
        with self.assertRaises(AssetFeedError):
            AssetFeedDataProvider(feeds=FEEDS)

    def test_copy_binds_the_feed_and_keeps_the_setup(self):
        provider, client = make_provider()
        bound = provider.copy(make_source("eth_mentions", symbol="ETH"))

        self.assertEqual("ETH", bound.symbol)
        self.assertEqual("asset_feed", bound.data_provider_identifier)
        bound.get_data()
        self.assertEqual([("ETH", "mentions", 365)], client.calls)

    def test_copies_do_not_share_data(self):
        provider, client = make_provider()
        btc = provider.copy(make_source())
        eth = provider.copy(make_source("eth_mentions", symbol="ETH"))

        btc.get_data()
        eth.get_data()

        self.assertEqual(
            [("BTC", "mentions", 365), ("ETH", "mentions", 365)], client.calls
        )

    def test_a_provider_without_a_feed_cannot_load_data(self):
        provider, _ = make_provider()

        with self.assertRaises(OperationalException):
            provider.get_data()


class TestBacktestData(unittest.TestCase):

    def setUp(self):
        provider, self.client = make_provider()
        self.provider = provider.copy(make_source())

    def test_today_is_left_out_because_it_is_not_over(self):
        frame = self.provider.get_data()

        self.assertEqual(date(2026, 12, 10), frame["date"].max())

    def test_frame_has_date_value_and_available_at(self):
        frame = self.provider.get_data()

        self.assertEqual(["date", "value", "available_at"], frame.columns)
        self.assertEqual(
            utc(2026, 12, 11), frame.filter(
                frame["date"] == date(2026, 12, 10)
            )["available_at"][0]
        )

    def test_a_day_is_not_visible_before_it_is_over(self):
        frame = self.provider.get_backtest_data(
            backtest_index_date=utc(2026, 12, 8, 12, 5)
        )

        self.assertEqual(date(2026, 12, 7), frame["date"].max())

    def test_a_day_is_visible_the_moment_it_ends(self):
        frame = self.provider.get_backtest_data(
            backtest_index_date=utc(2026, 12, 9)
        )

        self.assertEqual(date(2026, 12, 8), frame["date"].max())

    def test_availability_lag_delays_the_day(self):
        provider, _ = make_provider(availability_lag=timedelta(hours=6))
        provider = provider.copy(make_source())

        early = provider.get_backtest_data(
            backtest_index_date=utc(2026, 12, 9, 5, 59)
        )
        later = provider.get_backtest_data(
            backtest_index_date=utc(2026, 12, 9, 6, 0)
        )

        self.assertEqual(date(2026, 12, 7), early["date"].max())
        self.assertEqual(date(2026, 12, 8), later["date"].max())

    def test_vector_request_returns_the_whole_period(self):
        frame = self.provider.get_backtest_data(
            backtest_start_date=utc(2026, 11, 1),
            backtest_end_date=utc(2026, 12, 1),
        )

        self.assertEqual(date(2026, 11, 1), frame["date"].min())
        self.assertEqual(date(2026, 11, 30), frame["date"].max())
        self.assertEqual(
            utc(2026, 12, 1), frame["available_at"].max()
        )

    def test_index_date_is_not_needed_for_a_full_range(self):
        frame = self.provider.get_backtest_data(
            backtest_start_date=utc(2026, 11, 1),
            backtest_end_date=utc(2026, 12, 11),
            data_source=make_source(),
        )

        self.assertEqual(40, len(frame))

    def test_the_history_is_read_once_per_backtest(self):
        self.provider.prepare_backtest_data(
            utc(2026, 11, 1), utc(2026, 12, 1)
        )
        self.provider.get_backtest_data(
            backtest_index_date=utc(2026, 11, 20)
        )
        self.provider.get_backtest_data(
            backtest_index_date=utc(2026, 11, 21)
        )

        self.assertEqual(1, len(self.client.calls))

    def test_prepare_rejects_a_period_older_than_the_history(self):
        with self.assertRaises(OperationalException) as raised:
            self.provider.prepare_backtest_data(
                utc(2024, 1, 1), utc(2025, 1, 1)
            )

        self.assertIn("365 days", str(raised.exception))
        self.assertEqual([], self.client.calls)

    def test_an_old_decision_date_is_rejected_not_answered(self):
        with self.assertRaises(OperationalException):
            self.provider.get_backtest_data(
                backtest_index_date=utc(2025, 6, 1)
            )

        self.assertEqual([], self.client.calls)

    def test_an_old_vector_period_is_rejected_not_answered(self):
        with self.assertRaises(OperationalException):
            self.provider.get_backtest_data(
                backtest_start_date=utc(2025, 6, 1),
                backtest_end_date=utc(2025, 7, 1),
            )

        self.assertEqual([], self.client.calls)

    def test_a_period_ending_in_the_future_is_rejected(self):
        with self.assertRaises(OperationalException):
            self.provider.prepare_backtest_data(
                utc(2026, 11, 1), utc(2026, 12, 20)
            )

    def test_a_request_for_another_feed_is_rejected(self):
        with self.assertRaises(OperationalException):
            self.provider.get_backtest_data(
                backtest_index_date=utc(2026, 12, 1),
                data_source=make_source("eth_mentions", symbol="ETH"),
            )

    def test_naive_dates_are_read_as_utc(self):
        frame = self.provider.get_backtest_data(
            backtest_index_date=datetime(2026, 12, 9)
        )

        self.assertEqual(date(2026, 12, 8), frame["date"].max())


class TestLiveData(unittest.TestCase):

    def test_data_is_reused_until_it_is_old(self):
        clock = [NOW]
        client = FakeClient()
        provider = AssetFeedDataProvider(
            feeds=FEEDS,
            client=client,
            clock=lambda: clock[0],
            refresh_seconds=3600,
        ).copy(make_source())

        provider.get_data()
        clock[0] = NOW + timedelta(minutes=30)
        provider.get_data()
        self.assertEqual(1, len(client.calls))

        clock[0] = NOW + timedelta(minutes=61)
        provider.get_data()
        self.assertEqual(2, len(client.calls))

    def test_the_new_day_appears_after_midnight(self):
        clock = [utc(2026, 12, 11, 23, 30)]
        provider = AssetFeedDataProvider(
            feeds=FEEDS, client=FakeClient(), clock=lambda: clock[0]
        ).copy(make_source())

        self.assertEqual(date(2026, 12, 10), provider.get_data()["date"].max())

        clock[0] = utc(2026, 12, 12, 0, 30)

        self.assertEqual(date(2026, 12, 11), provider.get_data()["date"].max())


class TestDataQuality(unittest.TestCase):

    def test_missing_days_are_reported_not_filled(self):
        gap = date(2026, 12, 5)
        provider, _ = make_provider(client=FakeClient(gaps=[gap]))
        provider = provider.copy(make_source("btc_mood"))

        missing = provider.get_missing_data_dates(
            utc(2026, 12, 1), utc(2026, 12, 11)
        )

        self.assertEqual([utc(2026, 12, 5)], missing)
        self.assertEqual(
            9,
            provider.get_number_of_data_points(
                utc(2026, 12, 1), utc(2026, 12, 11)
            ),
        )

    def test_there_is_no_file_for_the_data(self):
        provider, _ = make_provider()

        self.assertIsNone(provider.get_data_source_file_path())

    def test_a_coin_without_data_gives_an_empty_frame(self):
        client = MagicMock()
        client.get_series.return_value = []
        provider = AssetFeedDataProvider(
            feeds=FEEDS, client=client, clock=lambda: NOW
        ).copy(make_source())

        frame = provider.get_data()

        self.assertEqual(0, len(frame))
        self.assertEqual(["date", "value", "available_at"], frame.columns)


def answer(payload):
    response = MagicMock()
    response.read.return_value = json.dumps(payload).encode()
    response.__enter__.return_value = response
    return response


def http_error(status, payload):
    return urllib.error.HTTPError(
        "https://api.assetfeed.com", status, "error", {},
        io.BytesIO(json.dumps(payload).encode()),
    )


URLOPEN = "quantrig_asset_feed.client.urllib.request.urlopen"


class TestClient(unittest.TestCase):

    def setUp(self):
        self.client = AssetFeedClient("test-key")

    def test_reads_points_oldest_first_and_skips_empty_days(self):
        payload = {"success": True, "data": {"series": [
            {"date": "2026-12-03", "value": None},
            {"date": "2026-12-02", "value": 7},
            {"date": "2026-12-01", "value": 4.5},
            {"date": "bad", "value": 1},
            {"date": "2026-12-04", "value": True},
        ]}}

        with patch(URLOPEN, return_value=answer(payload)):
            points = self.client.get_series("BTC", "mentions", 7)

        self.assertEqual(
            [(date(2026, 12, 1), 4.5), (date(2026, 12, 2), 7.0)], points
        )

    def test_sends_the_key_only_in_the_authorization_header(self):
        payload = {"success": True, "data": {"series": []}}

        with patch(URLOPEN, return_value=answer(payload)) as urlopen:
            self.client.get_series("BTC", "index", 30)

        request = urlopen.call_args.args[0]
        self.assertEqual("Bearer test-key", request.get_header("Authorization"))
        self.assertNotIn("test-key", request.full_url)
        self.assertIn("kind=index", request.full_url)
        self.assertIn("days=30", request.full_url)

    def test_a_rejected_key_gives_a_clear_error(self):
        error = http_error(
            401, {"success": False,
                  "error": {"message": "Invalid or revoked API key."}}
        )

        with patch(URLOPEN, side_effect=error):
            with self.assertRaises(AssetFeedError) as raised:
                self.client.get_series("BTC", "mentions", 7)

        self.assertEqual(401, raised.exception.status)
        self.assertIn("Invalid or revoked API key.", str(raised.exception))

    def test_an_answer_without_a_series_is_an_error(self):
        with patch(URLOPEN, return_value=answer({"success": False})):
            with self.assertRaises(AssetFeedError):
                self.client.get_series("BTC", "mentions", 7)

    def test_an_unknown_kind_is_rejected_before_any_request(self):
        with patch(URLOPEN) as urlopen:
            with self.assertRaises(AssetFeedError):
                self.client.get_series("BTC", "price", 7)

        urlopen.assert_not_called()

    def test_only_the_history_lengths_of_the_api_are_allowed(self):
        with self.assertRaises(AssetFeedError):
            self.client.get_series("BTC", "mentions", 180)

    def test_an_empty_key_is_rejected(self):
        with self.assertRaises(AssetFeedError):
            AssetFeedClient("  ")
