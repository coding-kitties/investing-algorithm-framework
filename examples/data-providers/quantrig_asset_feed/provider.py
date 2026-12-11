from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

import polars as pl

from ._framework import (
    DataProvider,
    DataSource,
    DataType,
    OperationalException,
)
from .client import KINDS, MAX_HISTORY_DAYS, AssetFeedClient

PROVIDER_IDENTIFIER = "asset_feed"

FRAME_SCHEMA = {
    "date": pl.Date,
    "value": pl.Float64,
    "available_at": pl.Datetime("us", "UTC"),
}


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AssetFeedDataProvider(DataProvider):
    """
    Data provider with the daily crowd attention and mood of a coin from
    AssetFeed (https://assetfeed.com/market-data/api).

    Every feed is one series of one coin. The frame a strategy gets has
    one row per finished UTC day:

    * ``date``: the day the value describes.
    * ``value``: the number of posts that mention the coin ("mentions") or
      the Sentiment Index from 0 (very bearish) to 100 (very bullish)
      ("index"). A day with too few posts has no index and no row.
    * ``available_at``: when the day became visible, which is the end of
      that UTC day plus ``availability_lag``.

    A strategy only sees rows whose ``available_at`` is not later than the
    decision time, so a backtest never uses a day before it was over. The
    data is daily and the API holds the last 365 days, so a backtest has to
    start inside that window. Older dates are rejected, never answered with
    current numbers. The history is what AssetFeed holds now, not a replay
    of what it showed back then.

    Args:
        api_key (str): Your AssetFeed API key.
        feeds (dict): Feed identifier -> {"symbol": "BTC", "kind":
            "mentions" or "index"}. The identifier is what a DataSource
            uses as its ``identifier``.
        availability_lag (timedelta): Extra delay after the end of a UTC
            day before the value is visible. Use it for a stricter test.
        refresh_seconds (int): How long live data is reused before it is
            read again.
        client: Something with ``get_series(coin, kind, days)``. Defaults
            to an AssetFeedClient built from ``api_key``.
        feed_identifier (str): The feed this instance serves. The
            framework sets it through ``copy``.
        clock: Returns the current UTC time. Only for tests.
    """
    data_type = DataType.CUSTOM
    data_provider_identifier = PROVIDER_IDENTIFIER

    def __init__(
        self,
        api_key: str = None,
        feeds: Dict[str, Dict[str, str]] = None,
        availability_lag: timedelta = timedelta(0),
        refresh_seconds: int = 3600,
        client: Any = None,
        feed_identifier: str = None,
        priority: int = 0,
        clock: Callable[[], datetime] = _now,
    ):
        self._feeds = self._validate_feeds(feeds or {})
        self._feed_identifier = feed_identifier

        if feed_identifier is not None and feed_identifier not in self._feeds:
            raise OperationalException(
                f"AssetFeed feed '{feed_identifier}' is not configured."
            )

        symbol = None

        if feed_identifier is not None:
            symbol = self._feeds[feed_identifier]["symbol"]

        super().__init__(
            data_provider_identifier=PROVIDER_IDENTIFIER,
            data_type=DataType.CUSTOM.value,
            symbol=symbol,
            priority=priority,
        )
        self._client = client or AssetFeedClient(api_key)
        self._availability_lag = availability_lag
        self._refresh_seconds = refresh_seconds
        self._clock = clock
        self._frame: Optional[pl.DataFrame] = None
        self._loaded_at: Optional[datetime] = None

    @staticmethod
    def _validate_feeds(feeds: Dict[str, Dict[str, str]]) -> Dict[str, Dict]:
        checked = {}

        for identifier, feed in feeds.items():
            symbol = feed.get("symbol")
            kind = feed.get("kind")

            if not isinstance(symbol, str) or not symbol.strip():
                raise OperationalException(
                    f"AssetFeed feed '{identifier}' needs a symbol."
                )

            if kind not in KINDS:
                raise OperationalException(
                    f"AssetFeed feed '{identifier}' needs a kind: "
                    f"{', '.join(KINDS)}."
                )

            checked[identifier] = {
                "symbol": symbol.strip().upper(),
                "kind": kind,
            }

        return checked

    def earliest_date(self) -> date:
        """The first UTC day the API can still return."""
        return _utc(self._clock()).date() - timedelta(
            days=MAX_HISTORY_DAYS - 1
        )

    def _window_problem(
        self, start_date: datetime = None, end_date: datetime = None
    ) -> Optional[str]:
        today = _utc(self._clock()).date()
        earliest = self.earliest_date()

        if start_date is not None and _utc(start_date).date() < earliest:
            return (
                f"AssetFeed history covers the last {MAX_HISTORY_DAYS} "
                f"days, from {earliest}. The requested period starts on "
                f"{_utc(start_date).date()}. Start later, or use this "
                f"provider live only."
            )

        if end_date is not None and _utc(end_date).date() > today:
            return (
                f"AssetFeed has no data after today ({today}). The "
                f"requested period ends on {_utc(end_date).date()}."
            )

        return None

    def has_data(
        self,
        data_source: DataSource,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> bool:
        """
        True when the data source asks for one of the configured feeds and,
        if dates are given, the period is inside the history AssetFeed has.
        """
        if not DataType.CUSTOM.equals(data_source.data_type):
            return False

        if data_source.data_provider_identifier != PROVIDER_IDENTIFIER:
            return False

        feed = self._feeds.get(data_source.identifier)

        if feed is None:
            return False

        if data_source.symbol is not None \
                and data_source.symbol.upper() != feed["symbol"]:
            return False

        return self._window_problem(start_date, end_date) is None

    def copy(self, data_source: DataSource = None) -> "AssetFeedDataProvider":
        """A provider for one feed, with its own data and the same setup."""
        feed_identifier = self._feed_identifier

        if data_source is not None and data_source.identifier is not None:
            feed_identifier = data_source.identifier

        provider = AssetFeedDataProvider(
            feeds=self._feeds,
            availability_lag=self._availability_lag,
            refresh_seconds=self._refresh_seconds,
            client=self._client,
            feed_identifier=feed_identifier,
            priority=self.priority,
            clock=self._clock,
        )
        provider.config = self.config
        return provider

    def prepare_backtest_data(
        self,
        backtest_start_date: datetime,
        backtest_end_date: datetime,
        fill_missing_data: bool = False,
        show_progress: bool = False,
    ) -> None:
        """
        Reads the history once. Raises if the period is outside the 365 days
        AssetFeed holds. Missing days are never filled.
        """
        problem = self._window_problem(
            backtest_start_date, backtest_end_date
        )

        if problem is not None:
            raise OperationalException(problem)

        self._load()

    def get_backtest_data(
        self,
        backtest_index_date: datetime = None,
        backtest_start_date: datetime = None,
        backtest_end_date: datetime = None,
        data_source: DataSource = None,
    ) -> pl.DataFrame:
        """
        With a ``backtest_index_date`` (event-driven backtest) returns the
        days that were over at that time. Without one (vectorized backtest)
        returns every day of the requested period together with its
        ``available_at``, so the strategy can line it up with its own bars.
        """
        self._check_data_source(data_source)
        problem = self._window_problem(
            backtest_index_date or backtest_start_date,
            backtest_end_date,
        )

        if problem is not None:
            raise OperationalException(problem)

        frame = self._load(refresh=False)
        return self._slice(
            frame, backtest_index_date, backtest_start_date, backtest_end_date
        )

    def get_data(
        self,
        date: datetime = None,
        start_date: datetime = None,
        end_date: datetime = None,
        save: bool = False,
    ) -> pl.DataFrame:
        """
        Live data. Returns the finished days, read again when older than
        ``refresh_seconds``. ``save`` is ignored: nothing is stored.
        """
        frame = self._load()
        return self._slice(frame, date, start_date, end_date)

    def get_number_of_data_points(
        self, start_date: datetime, end_date: datetime
    ) -> int:
        frame = self._load(refresh=False)
        return len(self._slice(frame, None, start_date, end_date))

    def get_missing_data_dates(
        self, start_date: datetime, end_date: datetime
    ) -> List[datetime]:
        """Finished UTC days in the period that have no value."""
        frame = self._load(refresh=False)
        have = set(frame["date"].to_list())
        now = _utc(self._clock())
        missing = []
        day = _utc(start_date).date()
        last = _utc(end_date).date()

        while day <= last:
            if self._available_at(day) <= now and day not in have:
                missing.append(datetime.combine(day, time.min, timezone.utc))

            day += timedelta(days=1)

        return missing

    def get_data_source_file_path(self) -> Optional[str]:
        return None

    def _bound_feed(self) -> Dict[str, str]:
        if self._feed_identifier is None:
            raise OperationalException(
                "This AssetFeed provider is not bound to a feed. "
                "Use copy(data_source) first."
            )

        return self._feeds[self._feed_identifier]

    def _check_data_source(self, data_source: DataSource = None) -> None:
        if data_source is not None \
                and data_source.identifier != self._feed_identifier:
            raise OperationalException(
                f"AssetFeed feed '{self._feed_identifier}' was asked for "
                f"data source '{data_source.identifier}'."
            )

    def _available_at(self, day: date) -> datetime:
        end_of_day = datetime.combine(
            day + timedelta(days=1), time.min, timezone.utc
        )
        return end_of_day + self._availability_lag

    def _load(self, refresh: bool = True) -> pl.DataFrame:
        now = _utc(self._clock())

        if self._frame is not None:
            age = (now - self._loaded_at).total_seconds()

            if not refresh or age < self._refresh_seconds:
                return self._frame

        feed = self._bound_feed()
        points = self._client.get_series(
            feed["symbol"], feed["kind"], MAX_HISTORY_DAYS
        )
        rows = [
            (day, value, self._available_at(day))
            for day, value in points
            if self._available_at(day) <= now
        ]
        self._frame = pl.DataFrame(
            rows, schema=FRAME_SCHEMA, orient="row"
        ).sort("date")
        self._loaded_at = now
        return self._frame

    @staticmethod
    def _slice(
        frame: pl.DataFrame,
        as_of: Optional[datetime],
        start_date: Optional[datetime],
        end_date: Optional[datetime],
    ) -> pl.DataFrame:
        if as_of is not None:
            frame = frame.filter(pl.col("available_at") <= _utc(as_of))

        if start_date is not None:
            frame = frame.filter(pl.col("date") >= _utc(start_date).date())

        if end_date is not None:
            frame = frame.filter(pl.col("available_at") <= _utc(end_date))

        return frame
