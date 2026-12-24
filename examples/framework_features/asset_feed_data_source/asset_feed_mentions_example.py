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
    python asset_feed_mentions_example.py

Everything the example needs is in this file: reading the API answer
(``parse_response``), the time a day becomes available (``add_availability``)
and the history window check (``make_window_validator``).
"""
import argparse
import functools
import http.client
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
DEFAULT_DAYS = 7
DATA_DELAY_DAYS = 2      # the newest value can be two days old

SOURCE_ID = "btc_mentions"


def chart_url(days):
    query = urllib.parse.urlencode({
        "class": ASSET_CLASS,
        "identifier": IDENTIFIER,
        "kind": KIND,
        "days": days,
    })
    return f"{API_URL}?{query}"


def parse_response(text, no_value=None):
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

    if no_value is not None:
        no_value.clear()

    for point in series:
        value = point.get("value")

        if value is None:
            if no_value is not None:
                no_value.add(point["date"])
            continue

        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or isinstance(value, float) \
                and not math.isfinite(value):
            raise OperationalException(
                f"AssetFeed mentions value {value!r} on {point.get('date')} "
                "is not a number."
            )

        # The column is a 64-bit integer.
        if not 0 <= value < 2 ** 63 or value != int(value):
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


def earliest_date(days):
    """
    First date an answer for ``days`` can hold. The data can arrive late,
    so the window may start up to DATA_DELAY_DAYS before ``days`` counted
    back from today.
    """
    today = datetime.now(timezone.utc).date()
    return today - timedelta(days=days - 1 + DATA_DELAY_DAYS)


def make_window_validator(days):
    """
    ``validate_window`` step. A request for dates that an answer for
    ``days`` cannot hold is rejected with a clear error before any data is
    read.
    """
    def validate_window(start, end):
        today = datetime.now(timezone.utc).date()
        earliest = earliest_date(days)

        for bound in (start, end):
            if bound is not None and not earliest <= bound.date() <= today:
                raise DataProviderValidationError(
                    f"AssetFeed history for days={days} covers {earliest} "
                    f"through {today} (UTC). Requested {bound.date()}. "
                    "Use a later start date or a larger --days."
                )

    return validate_window


def build_source(api_key, days, no_value=None):
    return DataSource.from_json_url(
        identifier=SOURCE_ID,
        url=chart_url(days),
        headers={"X-Api-Token": api_key},
        cache=False,
        pre_process=functools.partial(parse_response, no_value=no_value),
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
        "--days", type=int, default=DEFAULT_DAYS, choices=DAYS_OPTIONS,
        help=f"days of history to request (default: {DEFAULT_DAYS})",
    )
    parser.add_argument(
        "--start", type=utc_date,
        help="first day to show, YYYY-MM-DD (default: all that arrived)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    now = datetime.now(timezone.utc)
    start = args.start or datetime.combine(
        earliest_date(args.days), datetime.min.time(), tzinfo=timezone.utc
    )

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

    no_value = set()   # dates the API sent without a value
    source = build_source(api_key, args.days, no_value)
    provider = JSONURLDataProvider().copy(source)

    try:
        frame = provider.get_data(start_date=start, end_date=now)
        # Days that are not in the answer yet are late, not missing. So
        # gaps are only looked for between the values that arrived, and the
        # days sent without a value are added to them.
        gaps = []
        if len(frame) > 1:
            gaps = provider.get_missing_data_dates(
                frame["date"][0], frame["date"][-1]
            )
    except urllib.error.HTTPError as error:
        sys.exit(f"error: AssetFeed answered HTTP {error.code} {error.reason}")
    except (OSError, http.client.HTTPException) as error:
        # No connection, a timeout or an answer that was cut off.
        sys.exit(f"error: could not read the AssetFeed answer: {error!r}")
    except UnicodeDecodeError:
        sys.exit("error: AssetFeed did not answer with readable text.")
    except OperationalException as error:
        sys.exit(f"error: {error}")

    if frame.is_empty():
        print(f"{IDENTIFIER} {KIND}: no values since {start.date()} yet.")
        return

    print(f"{IDENTIFIER} {KIND}, days={args.days}, {len(frame)} values "
          f"from {frame['date'][0]:%Y-%m-%d} to {frame['date'][-1]:%Y-%m-%d}")
    print("date        value   available_at (UTC)")

    for row in frame.iter_rows(named=True):
        print(f"{row['date']:%Y-%m-%d}  {row['value']:>6}  "
              f"{row['available_at']:%Y-%m-%d %H:%M}")

    missing = {day.date().isoformat() for day in gaps} | {
        day for day in no_value
        if start.date().isoformat() <= day < now.date().isoformat()
    }

    if missing:
        print("days without a value:", ", ".join(sorted(missing)))


if __name__ == "__main__":
    main()
