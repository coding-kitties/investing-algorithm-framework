"""
This example demonstrates how to combine daily BTC/EUR data with AssetFeed
sentiment and mentions using a ConfluenceScoringStrategy.
"""

import json
import os
import sys
import urllib.error
from datetime import datetime, timedelta, timezone

import polars as pl

from investing_algorithm_framework import (
    BacktestDateRange, BacktestWindow, ConfluenceScoreConfig,
    ConfluenceScoringStrategy, DataProviderValidationError, DataSource,
    IndicatorConfig, IndicatorRule, JSONURLDataProvider, PositionSize,
    Schedule, SignalSide, Study, TimeUnit, Universe, create_app, BacktestEngine
)
from quantrig_viz import backtest_table

DAYS = 7  # history to request: 3, 7, 14, 30, 90, 180 or 365
NAMES = {"index": "btc_sentiment", "mentions": "btc_mentions"}


def extract_series(text):
    """
    Helper function to extract the series data
    from the AssetFeed API response.

    Args:
        text (str): The raw JSON response from the AssetFeed API.

    Returns:
        str: A JSON string containing only the series data.
    """
    payload = json.loads(text)

    if payload.get("success") is not True:
        raise ValueError(f"AssetFeed request failed: {payload.get('error')}")

    return json.dumps(payload["data"]["series"])


def add_availability(frame):
    """
    Helper function to add the availability column to the DataFrame.

    Args:
        frame (DataFrame (Polars)): The DataFrame containing the series data.

    Returns:
        DataFrame (Polars): The DataFrame with an added "available_at" column.
    """
    return frame.filter(pl.col("value").is_not_null()).with_columns(
        (pl.col("date") + pl.duration(days=1)).alias("available_at"))


def validate_window(start, end):
    """
    Helper function to validate the backtest window against the available data range
    on AssetFeed.com.

    Args:
        start (datetime): The start of the backtest window.
        end (datetime): The end of the backtest window.

    Raises:
        DataProviderValidationError: If the backtest window is earlier than the available data.
    """
    earliest = datetime.now(timezone.utc).date() - timedelta(days=DAYS + 1)

    if any(bound and bound.date() < earliest for bound in (start, end)):
        raise DataProviderValidationError(
            f"days={DAYS} only reaches back to {earliest}"
        )


def create_asset_feed_data_source(kind):
    """
    Factory function to create a DataSource for the AssetFeed API based on
    the kind of data requested.

    Args:
        kind (str): The type of data to request from the AssetFeed API.
                    Should be one of "index" or "mentions".

    Returns:
        DataSource: A DataSource object configured for the specified kind of AssetFeed data.
    """
    return DataSource.from_json_url(
        identifier=NAMES[kind],
        url="https://api.assetfeed.com/api/v2/get_chart_data"
            f"?class=crypto&identifier=bitcoin&kind={kind}&days={DAYS}",
        headers={"X-Api-Token": os.environ["ASSETFEED_API_KEY"]},
        pre_process=extract_series,
        post_process=add_availability,
        date_column="date",
        availability_column="available_at",
        validate_window=validate_window,
        refresh_interval="1h",
    )


class AssetFeedExampleStrategy(ConfluenceScoringStrategy):
    schedule = Schedule.every(1, TimeUnit.DAY)
    symbols = ["BTC"]
    data_sources = [
        DataSource(
            identifier="btc_daily",
            symbol="BTC/EUR",
            market="BITVAVO",
            data_type="OHLCV",
            time_frame="1d",
            warmup_window=30,
            pandas=True,
        ),
        create_asset_feed_data_source("index"),
        create_asset_feed_data_source("mentions"),
    ]
    indicator_configs = [
        IndicatorConfig(
            id="rsi",
            indicator="rsi",
            period=14,
            data_source="btc_daily",
            timeframe="1d",
        ),
        IndicatorConfig(
            id="sentiment",
            data_source="btc_sentiment",
            source_column="value",
            symbol="BTC",
        ),
        IndicatorConfig(
            id="mentions",
            data_source="btc_mentions",
            source_column="value",
            symbol="BTC",
        ),
    ]
    confluence_cards = [
        ConfluenceScoreConfig(
            id="confirmed_entry",
            side=SignalSide.OPEN_LONG,
            rules={
                "oversold": IndicatorRule(
                    indicator_id="rsi",
                    threshold=30,
                    comparison="le",
                    group_weights={"entry": 1},
                ),
                "low_sentiment": IndicatorRule(
                    indicator_id="sentiment",
                    threshold=60,
                    comparison="lt",
                ),
                "low_mentions": IndicatorRule(
                    indicator_id="mentions",
                    threshold=100,
                    comparison="lt",
                ),
            },
            gates=("low_sentiment", "low_mentions"), # These gates must pass for entry to be allowed
            group_aggregation={"entry": "sum"},
            group_thresholds={"entry": 1},
        ),
        ConfluenceScoreConfig(
            id="overbought_exit", side=SignalSide.CLOSE_LONG,
            rules={
                "overbought": IndicatorRule(
                    indicator_id="rsi",
                    threshold=70,
                    comparison="ge",
                    group_weights={"exit": 1},  # Rule part of the exit confluence group
                ),
            },
            group_thresholds={"exit": 1},  # Threshold for the exit confluence group
        ),
    ]
    position_sizes = [
        PositionSize(symbol="BTC", percentage_of_portfolio=20),
    ]


app = create_app()
app.add_data_provider(JSONURLDataProvider())  # serves from_json_url()
app.add_market(market="BITVAVO", trading_symbol="EUR", initial_balance=1000)

now = datetime.now(timezone.utc)\
    .replace(hour=0, minute=0, second=0, microsecond=0)

window = BacktestDateRange(
    start_date=now - timedelta(days=DAYS - 2),
    end_date=now,
    name="first_window"
)

study = Study(
    universe=Universe(
        key="btc",
        symbols=["BTC"],
        market="BITVAVO",
        trading_symbol="EUR"
    ),
    initial_capital=1000,
    backtest_windows=[BacktestWindow(train_range=window)],
    engines=[BacktestEngine.EVENT_DRIVEN]
)

try:
    backtest_index = app.run_backtest(
        strategy=AssetFeedExampleStrategy(),
        study=study,
    )
    table = backtest_table(
        backtests=backtest_index, engine="vector", level="summary", precision=2,
    )

    # Print the table
    table.display()
except urllib.error.HTTPError as error:  # show why the API refused
    sys.exit(f"AssetFeed: HTTP {error.code} {error.read().decode()[:300]}")
