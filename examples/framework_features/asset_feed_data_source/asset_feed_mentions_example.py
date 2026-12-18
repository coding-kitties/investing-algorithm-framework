"""
AssetFeed daily mentions of BTC as a data source.

Reads the number of posts that mention Bitcoin each day, from AssetFeed,
with ``DataSource.from_json_url()`` and prints it.

What it pulls:
    GET https://api.assetfeed.com/api/v2/get_chart_data
        ?class=crypto&identifier=bitcoin&kind=mentions&days=<days>
    header: X-Api-Token

Required:
    ASSETFEED_API_KEY   your own AssetFeed API key, as an environment variable
                        (https://assetfeed.com/market-data/api)

Run:
    cd examples/framework_features/asset_feed_data_source
    python asset_feed_mentions_example.py --days 30

Everything the example needs is in this file: reading the API answer
(``parse_response``), the time a day becomes available (``add_availability``)
and the history window check (``make_window_validator``).
"""
import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone

import polars as pl

from investing_algorithm_framework import (
    DataSource,
    JSONURLDataProvider,
    OperationalException,
)
from investing_algorithm_framework.domain.exceptions import (
    DataProviderValidationError,
)

API_URL = "https://api.assetfeed.com/api/v2/get_chart_data"
API_KEY_ENV = "ASSETFEED_API_KEY"

# The four query parameters of the endpoint. All four are sent.
ASSET_CLASS = "crypto"   # class: crypto, stock, etf, forex or commodity
IDENTIFIER = "bitcoin"   # identifier: the asset slug or ticker
KIND = "mentions"        # kind: "mentions" (here) or "index" (other example)
DAYS_OPTIONS = (3, 7, 14, 30, 90, 180, 365)   # days: history to request

SOURCE_ID = "btc_mentions"


def chart_url(days):
    query = urllib.parse.urlencode({
        "class": ASSET_CLASS,
        "identifier": IDENTIFIER,
        "kind": KIND,
        "days": days,
    })
    return f"{API_URL}?{query}"


def parse_response(text):
    """
    ``pre_process`` step. Turns the API answer

        {"success": true, "data": {"asset": {...},
         "series": [{"date": "2026-12-08", "value": 1184}, ...]}}

    into the records the framework reads: [{"date": ..., "value": ...}].
    A day without a number (value null) has no record and is never filled
    in. A mention count must be a whole number of 0 or more.
    """
    try:
        payload = json.loads(text)
    except ValueError as error:
        raise OperationalException(
            "AssetFeed did not answer with JSON."
        ) from error

    if not isinstance(payload, dict) or not payload.get("success"):
        error = payload.get("error") if isinstance(payload, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        raise OperationalException(
            f"AssetFeed returned no data: {message or 'success is not true'}."
        )

    try:
        series = payload["data"]["series"]
    except (KeyError, TypeError) as error:
        raise OperationalException(
            "AssetFeed answer has no data.series."
        ) from error

    values = {}

    for point in series:
        value = point.get("value")

        if value is None:
            continue

        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value):
            raise OperationalException(
                f"AssetFeed mentions value {value!r} on {point.get('date')} "
                "is not a number."
            )

        if value < 0 or value != int(value):
            raise OperationalException(
                f"AssetFeed mentions value {value} on {point.get('date')} "
                "is not a count of 0 or more."
            )

        values[point["date"]] = int(value)

    if not values:
        raise OperationalException("AssetFeed returned no mentions.")

    return json.dumps([
        {"date": day, "value": value} for day, value in sorted(values.items())
    ])


def add_availability(frame):
    """
    ``post_process`` step. Adds ``available_at``: the end of the UTC day a
    value describes. The framework only returns a row once its
    ``available_at`` has passed, so the value of day D is used from the
    close of day D and never before. The current UTC day is not over yet,
    so it is not returned.
    """
    return frame.with_columns(
        pl.col("value").cast(pl.Int64),
        (pl.col("date") + pl.duration(days=1)).alias("available_at"),
    )


def make_window_validator(days):
    """
    ``validate_window`` step. The API holds ``days`` days of history,
    counting today. A request outside that window is rejected with a clear
    error before any data is read.
    """
    def validate_window(start, end):
        today = datetime.now(timezone.utc).date()
        earliest = today - timedelta(days=days - 1)

        for bound in (start, end):
            if bound is not None and not earliest <= bound.date() <= today:
                raise DataProviderValidationError(
                    f"AssetFeed history for days={days} covers {earliest} "
                    f"through {today} (UTC). Requested {bound.date()}. "
                    "Use a later start date or a larger --days."
                )

    return validate_window


def build_source(api_key, days):
    return DataSource.from_json_url(
        identifier=SOURCE_ID,
        url=chart_url(days),
        headers={"X-Api-Token": api_key},
        cache=False,
        pre_process=parse_response,
        date_column="date",
        date_format="%Y-%m-%d",
        post_process=add_availability,
        availability_column="available_at",
        expected_interval=timedelta(days=1),
        missing_data_policy="report",
        validate_window=make_window_validator(days),
    )


def utc_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"'{text}' is not a date, use YYYY-MM-DD"
        )


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Print the AssetFeed daily mentions of BTC."
    )
    parser.add_argument(
        "--days", type=int, default=30, choices=DAYS_OPTIONS,
        help="days of history to request (default: 30)",
    )
    parser.add_argument(
        "--start", type=utc_date,
        help="first day to show, YYYY-MM-DD (default: first day of history)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    now = datetime.now(timezone.utc)
    start = args.start or (
        now - timedelta(days=args.days - 1)
    ).replace(hour=0, minute=0, second=0, microsecond=0)

    # Check the window first, so a wrong start date fails before a request.
    try:
        make_window_validator(args.days)(start, now)
    except DataProviderValidationError as error:
        sys.exit(f"error: {error}")

    api_key = os.environ.get(API_KEY_ENV, "").strip()

    if not api_key:
        sys.exit(
            f"error: set {API_KEY_ENV} to your own AssetFeed API key. "
            "See https://assetfeed.com/market-data/api"
        )

    source = build_source(api_key, args.days)
    provider = JSONURLDataProvider().copy(source)

    try:
        frame = provider.get_data(start_date=start, end_date=now)
        missing = provider.get_missing_data_dates(start, now)
    except urllib.error.HTTPError as error:
        sys.exit(f"error: AssetFeed answered HTTP {error.code} {error.reason}")
    except OperationalException as error:
        sys.exit(f"error: {error}")

    print(f"{IDENTIFIER} {KIND}, days={args.days}, from {start.date()}")
    print("date        value   available_at (UTC)")

    for row in frame.iter_rows(named=True):
        print(f"{row['date']:%Y-%m-%d}  {row['value']:>6}  "
              f"{row['available_at']:%Y-%m-%d %H:%M}")

    if missing:
        print("days without a value:", ", ".join(
            day.date().isoformat() for day in missing
        ))


if __name__ == "__main__":
    main()
