"""A dummy strategy that reads AssetFeed's daily BTC sentiment and mentions."""
import json
import os
import sys
import urllib.error
from datetime import datetime, timedelta, timezone

import polars as pl
from investing_algorithm_framework import (
    BacktestDateRange, BacktestWindow, DataSource, JSONURLDataProvider,
    Schedule, Study, TimeUnit, TradingStrategy, Universe, create_app)
from investing_algorithm_framework.domain.exceptions import (
    DataProviderValidationError)

DAYS = 7  # history to request: 3, 7, 14, 30, 90, 180 or 365
NAMES = {"index": "btc_sentiment", "mentions": "btc_mentions"}


class Headers(dict):  # run_backtest hashes data sources, so dicts fail
    def __hash__(self):
        return hash(tuple(self.items()))


def extract_series(text):
    payload = json.loads(text)
    if payload.get("success") is not True:
        raise ValueError(f"AssetFeed request failed: {payload.get('error')}")
    return json.dumps(payload["data"]["series"])


def add_availability(frame):  # a day's value is known once the day is over
    return frame.filter(pl.col("value").is_not_null()).with_columns(
        (pl.col("date") + pl.duration(days=1)).alias("available_at"))


def validate_window(start, end):
    # The newest value can be two days old, so the history starts that early.
    earliest = datetime.now(timezone.utc).date() - timedelta(days=DAYS + 1)
    if any(bound and bound.date() < earliest for bound in (start, end)):
        raise DataProviderValidationError(
            f"days={DAYS} only reaches back to {earliest}")


def asset_feed(kind):
    return DataSource.from_json_url(
        identifier=NAMES[kind],
        url="https://api.assetfeed.com/api/v2/get_chart_data"
            f"?class=crypto&identifier=bitcoin&kind={kind}&days={DAYS}",
        headers=Headers({"X-Api-Token": os.environ["ASSETFEED_API_KEY"]}),
        pre_process=extract_series,
        post_process=add_availability,
        date_column="date",
        availability_column="available_at",
        validate_window=validate_window,
        refresh_interval="1h",
    )


class AssetFeedStrategy(TradingStrategy):
    schedule = Schedule.every(1, TimeUnit.DAY)
    data_sources = [asset_feed("index"), asset_feed("mentions")]

    def run_strategy(self, context, data):
        for name in NAMES.values():
            for row in data[name].tail(1).iter_rows(named=True):
                print(f"{name}: {row['value']} on {row['date']:%Y-%m-%d}")


app = create_app()
app.add_data_provider(JSONURLDataProvider())  # serves from_json_url()
app.add_market(market="BITVAVO", trading_symbol="EUR", initial_balance=1000)
now = datetime.now(timezone.utc).replace(
    hour=0, minute=0, second=0, microsecond=0)
window = BacktestDateRange(now - timedelta(days=DAYS - 2), now)
try:
    app.run_backtest(strategy=AssetFeedStrategy(), study=Study(
        universe=Universe(key="btc", symbols=["BTC"], market="BITVAVO",
                          trading_symbol="EUR"),
        initial_capital=1000,
        backtest_windows=[BacktestWindow(train_range=window)]))
except urllib.error.HTTPError as error:  # show why the API refused
    sys.exit(f"AssetFeed: HTTP {error.code} {error.read().decode()[:300]}")
