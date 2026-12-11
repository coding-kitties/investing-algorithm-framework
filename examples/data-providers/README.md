# Data provider example: AssetFeed

This folder shows how to write a custom `DataProvider` that works in both
event and vector backtests and in live trading. The data comes from
[AssetFeed](https://assetfeed.com/market-data/api): the number of posts that
mention a coin each day, and a Sentiment Index from 0 (very bearish) to 100
(very bullish).

```
data-providers/
  quantrig_asset_feed/      the provider package
  asset_feed_example.py     a strategy that reads the data next to prices
  tests/                    unit tests and a full offline backtest
```

## Quick start

```python
from quantrig_asset_feed import AssetFeedDataProvider

app.add_data_provider(
    AssetFeedDataProvider(
        api_key="...",
        feeds={
            "btc_mentions": {"symbol": "BTC", "kind": "mentions"},
            "btc_mood": {"symbol": "BTC", "kind": "index"},
        },
    )
)
```

A strategy asks for a feed with a custom data source and reads it by
identifier:

```python
DataSource(
    identifier="btc_mood",
    data_provider_identifier="asset_feed",
    data_type=DataType.CUSTOM,
    symbol="BTC",
)

def generate_signals(self, context, data):
    mood = data["btc_mood"]      # columns: date, value, available_at
```

`asset_feed_example.py` is a complete strategy. Set `ASSETFEED_API_KEY`
and run it from this folder.

## How the backtest rules are met

| Rule | What the provider does |
| --- | --- |
| `has_data` matches provider and feed | Checks the data type, the provider identifier, the feed identifier, the coin, and that the requested dates fit the history the API holds. |
| `prepare_backtest_data` loads earlier history | Loads the whole available series once, so a lookback before the start date works as long as it is inside the history. |
| `get_backtest_data` returns what was known at each decision time | Every row has `available_at`, the end of its UTC day plus an optional `availability_lag`. A row is returned only when `available_at` is not later than the backtest index date. |
| Vector backtests have no index date | The rows inside the requested start and end are returned, again only finished days. |
| No current data for old dates | A request that starts before the history raises an error that names the limit. Nothing is answered with today's numbers. |
| Missing data is not hidden | `get_missing_data_dates` lists days without a value, for example an index day with too few posts. They are never filled in. |

## Limits to know about

* The data is daily, and the API holds the last 365 days. A backtest has to
  start inside that window. For older periods, use the provider in live
  mode only.
* The history is what AssetFeed holds now. It is not a replay of what the
  service showed on a past day, so a later correction to a day is visible
  in a backtest. Use `availability_lag` to add a safety margin.
* The current UTC day is not finished and is never returned.

## Tests

From the repository root:

```
python -m pytest examples/data-providers/tests
```

The tests use a stand-in client with a fixed clock, so they need no key and
no network. `test_example_backtest.py` runs the example strategy through a
real event-driven backtest with synthetic prices.
