---
sidebar_position: 6
---

# Custom Data Providers

Learn how the data provider system works and how to build your own data provider to integrate any data source into the framework.

## How Data Providers Work

The framework uses a **priority-based provider resolution** system. When a strategy declares a `DataSource`, the framework automatically finds the right data provider to fulfill it:

1. **Registration** — All data providers are registered in a `DataProviderIndex`
2. **Matching** — When a `DataSource` is declared, the framework calls `has_data()` on each registered provider
3. **Priority** — If multiple providers match, the one with the lowest `priority` value wins
4. **Instantiation** — The winning provider's `copy()` method creates a dedicated instance for that data source
5. **Data retrieval** — The framework calls `get_data()` (live) or `get_backtest_data()` (backtesting) on the matched provider

```
DataSource("AAPL", market="YAHOO", time_frame="1d")
                │
                ▼
      ┌─────────────────────┐
      │  DataProviderIndex   │
      │  ┌─────────────────┐ │
      │  │  has_data()?    │ │  ← loops all registered providers
      │  └─────────────────┘ │
      └──────────┬──────────┘
                 │
    ┌────────────┤
    ▼            ▼
  CCXT        Yahoo
  ✗            ✓
                │
                ▼
         copy(data_source)
                │
                ▼
       Dedicated instance
       for AAPL / 1d / YAHOO
```

### Optional Availability Hooks

Set `validate_window=check_window` on a `DataSource` to enforce availability
rules for any framework-managed `DataProvider`, including OHLCV, ticker, and
custom providers. Provider authors can supply a default by passing
`validate_window` to `DataProvider.__init__`; a hook on the source takes
precedence. Providers should return a dedicated instance from `copy()`.

The framework validates the warm-up-adjusted range after provider selection
and before starting a backtest. It also checks dated reads. For direct calls
to a custom provider outside the framework, call `validate_request_window()`
before fetching or returning data if the provider implements its own reads.
See the fixed-archive example below for the callback signature and exception.

## Built-in Data Providers

The framework ships with these OHLCV data providers:

| Provider | Market | API Key Required | Supported Assets |
|----------|--------|-----------------|------------------|
| `CCXTOHLCVDataProvider` | Any CCXT exchange (e.g. `BINANCE`, `BITVAVO`) | Depends on exchange | Crypto |
| `YahooOHLCVDataProvider` | `YAHOO` | No | Stocks, ETFs, indices, forex, crypto |
| `CSVOHLCVDataProvider` | N/A | No | Any (from local CSV files) |
| `PandasOHLCVDataProvider` | N/A | No | Any (from pandas DataFrames) |

All OHLCV providers return data as [Polars](https://pola.rs/) DataFrames with columns: `Datetime`, `Open`, `High`, `Low`, `Close`, `Volume`.

## HTTP Data Sources (JSON, CSV, and Parquet)

For tabular HTTP APIs, start with `DataSource.from_json_url()`,
`DataSource.from_csv_url()`, or `DataSource.from_parquet_url()` rather than writing
another HTTP client. Their built-in providers share `HTTPDataProvider`,
which handles requests, authentication headers, caching, refresh intervals,
and preprocessing/postprocessing. Provider selection still uses the format's
provider identifier; the HTTP base itself is abstract.

`HTTPDataProvider` is available from `investing_algorithm_framework`.
The old import
`investing_algorithm_framework.infrastructure.data_providers.base_url.BaseURLDataProvider`
remains an alias for compatibility. The original factory names
`from_json()`, `from_csv()`, and `from_parquet()` also remain aliases.

### Publication Timing, History Limits, and Gaps

The following settings are optional and shared by all three HTTP formats:

| Setting | Meaning |
|---------|---------|
| `date_column` | Observation timestamp, such as the trading date a closing price describes. Required when temporal settings below are enabled. |
| `availability_column` | Publication timestamp. May be created in `post_process`. Decision/end cutoffs use this column instead of the observation timestamp. |
| `max_history_days` | Positive rolling history limit in UTC calendar days, **including today**. For example, 365 means today and the previous 364 days, not 365 guaranteed complete observations. |
| `expected_interval` | Positive `timedelta` for gap detection. Expected timestamps align to the Unix epoch; daily timestamps align to midnight UTC. |
| `missing_data_policy` | `"report"` (default) leaves gaps unfilled; call the provider's `get_missing_data_dates(start, end)` to inspect them. `"raise"` rejects requested ranges containing missing completed intervals. Requires `expected_interval`. |
| `validate_window` | Optional callback for custom availability rules. It receives UTC request bounds and can reject a request before any data is read. |

With temporal settings enabled:

- Naive timestamps are interpreted as UTC. Invalid or missing configured
  timestamp columns raise a `DataProviderValidationError` (an
  `OperationalException`), rather than returning unfiltered data.
- Start bounds are inclusive and apply to observations. End bounds are
  inclusive and apply to publication timestamps (or observations when no
  availability column is configured). Event-driven backtests also apply
  the simulated decision-time cutoff; live reads apply the current time.
- History limits are checked before fetching or reading cached data.
  Backtest registration also validates the strategy's warm-up start, so an
  unsupported range produces the history-limit error, not "No data provider
  found". Validation errors propagate out of backtest preparation.
- Gap detection checks observation timestamps, excludes intervals that have
  not finished, and never fills or estimates values. Strict checks respect
  the simulated decision time. They do not model an additional publication
  delay for an absent observation.
- Without these settings, existing HTTP sources retain their previous
  behavior.

### Example: Historical Stock Prices with a 90-Day Limit

Suppose a stock API serves daily closing prices for the last **90 UTC
calendar days**, including today. The endpoint below is illustrative:
replace it and the API key with your own. A response might look like this:

```json
{
  "symbol": "ACME",
  "data": {
    "bars": [
      {"session": "2026-12-08", "close": "102.50", "published_at": "2026-12-08T21:05:00Z"},
      {"session": "2026-12-09", "close": "103.20", "published_at": "2026-12-09T21:05:00Z"}
    ]
  }
}
```

`pre_process` flattens the nested response into JSON records with stable
column names. The JSON provider loads those records into Polars and parses
`date`; `post_process` converts numeric strings and publication timestamps
to typed columns.

```python
import json
import os
from datetime import datetime, timedelta, timezone

import polars as pl
from investing_algorithm_framework import DataSource, JSONURLDataProvider
from investing_algorithm_framework.domain.exceptions import (
    DataProviderValidationError,
)


def normalize_response(text):
    bars = json.loads(text)["data"]["bars"]
    return json.dumps([
        {
            "date": bar["session"],
            "close": bar["close"],
            "available_at": bar["published_at"],
        }
        for bar in bars
    ])


def normalize_types(frame):
    return frame.with_columns(
        pl.col("close").cast(pl.Float64),
        pl.col("available_at").str.to_datetime(time_zone="UTC"),
    )


stock_history = DataSource.from_json_url(
    identifier="acme_daily_close",
    url="https://market-data.example.com/v1/stocks/ACME/bars?days=90",
    headers={"Authorization": f"Bearer {os.environ['STOCK_DATA_API_KEY']}"},
    cache=True,
    refresh_interval="1h",
    pre_process=normalize_response,
    date_column="date",
    date_format="%Y-%m-%d",
    post_process=normalize_types,
    availability_column="available_at",
    max_history_days=90,
    expected_interval=timedelta(days=1),
    missing_data_policy="report",
)
```

The normalized Polars DataFrame looks like this:

| `date` (`Datetime`, UTC) | `close` (`Float64`) | `available_at` (`Datetime`, UTC) |
| --- | ---: | --- |
| 2026-12-08 00:00 | 102.50 | 2026-12-08 21:05 |
| 2026-12-09 00:00 | 103.20 | 2026-12-09 21:05 |

Add `stock_history` to a strategy's `data_sources` to select the built-in
JSON provider automatically. This is a custom closing-price series, not
an OHLCV execution feed. To try the provider directly:

```python
provider = JSONURLDataProvider().copy(stock_history)
today = datetime.now(timezone.utc).replace(
    hour=0, minute=0, second=0, microsecond=0,
)
start = today - timedelta(days=7)

# Reject an unsupported date range before fetching.
try:
    provider.prepare_backtest_data(today - timedelta(days=120), today)
except DataProviderValidationError as exc:
    print(exc)  # HTTP data history covers the last 90 days (...).

provider.prepare_backtest_data(start, today)

# At the simulated decision time, only already-published prices appear.
print(provider.get_backtest_data(
    backtest_start_date=start,
    backtest_index_date=today - timedelta(hours=12),
))

# Full-range reads retain available_at for joins against decision times.
print(provider.get_backtest_data(
    backtest_start_date=start,
    backtest_end_date=today,
))

# Reports missing completed UTC days without filling them.
print(provider.get_missing_data_dates(start, today))
```

- **Fetch and cache:** `headers` authenticates the GET request. The URL's
  `days` parameter requests the history; `max_history_days` enforces the
  advertised limit independently. `cache` and `refresh_interval` control
  reuse and hourly refresh for live reads. Backtests reuse the snapshot
  loaded during preparation.
- **Publication timing:** The Dec 9 close is hidden at noon UTC on Dec 9
  and visible from 21:05 UTC. Vectorized strategies must join on
  `available_at`, not `date`, to avoid seeing later publications early.
- **Missing observations:** This daily cadence checks calendar days, not
  exchange sessions. Weekends and holidays can appear in the report.
  Use `"raise"` only when all completed intervals in the requested range
  are expected to contain observations. Out-of-window requests raise
  regardless of the missing-data policy.

#### Custom availability rules

For a fixed archive or a source with symbol-specific limits, pass
`validate_window=validate_archive_window` to `DataSource.from_json_url()`,
`from_csv_url()`, or `from_parquet_url()`. For example:

```python
def validate_archive_window(start_date, end_date):
    first = datetime(2026, 1, 1, tzinfo=timezone.utc)
    last = datetime(2026, 12, 31, 23, 59, 59, 999999, tzinfo=timezone.utc)
    for bound in (start_date, end_date):
        if bound is not None and not first <= bound <= last:
            raise DataProviderValidationError(
                f"Requested {bound.isoformat()}; archive only covers 2026 UTC."
            )
```

The callback receives two UTC-aware `datetime` values for a range, or the
same value twice for a single decision time. A missing bound is `None`.
Requests with no dates skip the callback. If both a range and a decision
time are supplied, they are checked separately. Backtest registration
checks the range including warm-up before the run starts. Dated reads also
validate before using the network or cache, so keep the callback lightweight.

Use the callback instead of `max_history_days` for an archive without a
rolling limit, or alongside it for an additional constraint. It validates
the request, not the returned rows; it does not change normalization or
slicing.

## Creating a Custom OHLCV Data Provider

The easiest way to add a new data source is to extend `OHLCVDataProviderBase`. This base class handles all the boilerplate — storage caching, date range resolution, backtesting, `copy()` — and you only need to implement the API-specific download logic.

### Minimal Example

```python
import polars as pl
from datetime import datetime
from investing_algorithm_framework import OHLCVDataProviderBase

class MyBrokerOHLCVDataProvider(OHLCVDataProviderBase):
    # The market string that DataSources will use
    market_name = "MY_BROKER"

    # Unique identifier for this provider
    data_provider_identifier = "my_broker_ohlcv"

    # Map framework timeframes to your API's format
    timeframe_map = {
        "1m": "1min",
        "5m": "5min",
        "1h": "60min",
        "1d": "daily",
    }

    def _download_ohlcv(
        self,
        symbol: str,
        time_frame,
        start_date: datetime,
        end_date: datetime,
    ) -> pl.DataFrame:
        """
        Download OHLCV data from your broker's API.

        Must return a Polars DataFrame with columns:
        Datetime (timezone-aware UTC), Open, High, Low, Close, Volume
        """
        import my_broker_sdk

        api_key = self._get_api_key()  # reads from MarketCredential
        client = my_broker_sdk.Client(api_key)

        interval = self._get_provider_interval()  # resolves from timeframe_map
        raw_data = client.get_candles(
            symbol=symbol,
            interval=interval,
            start=start_date.isoformat(),
            end=end_date.isoformat(),
        )

        # Convert to the required DataFrame format
        import pandas as pd
        df = pd.DataFrame(raw_data)
        df["Datetime"] = pd.to_datetime(df["timestamp"], utc=True)
        df = df.rename(columns={
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
            "volume": "Volume",
        })

        return pl.from_pandas(
            df[["Datetime", "Open", "High", "Low", "Close", "Volume"]]
        )
```

### Using It

```python
from investing_algorithm_framework import (
    create_app,
    DataSource,
    MarketCredential,
    TradingStrategy,
    TimeUnit,
)

app = create_app()

# Register API credentials
app.add_market_credential(
    MarketCredential(
        market="MY_BROKER",
        api_key="your_api_key",
    )
)

# Register the custom provider
app.add_data_provider(MyBrokerOHLCVDataProvider())

# Use it in a strategy
class MyStrategy(TradingStrategy):
    time_unit = TimeUnit.DAY
    interval = 1
    symbols = ["AAPL"]

    data_sources = [
        DataSource(
            identifier="aapl_daily",
            market="MY_BROKER",     # matches market_name
            symbol="AAPL",
            data_type="OHLCV",
            time_frame="1d",        # must be in timeframe_map
            warmup_window=50,
        ),
    ]
```

## OHLCVDataProviderBase Reference

### Class Attributes

| Attribute | Type | Required | Description |
|-----------|------|----------|-------------|
| `market_name` | `str` | Yes | The market identifier string (e.g. `"MY_BROKER"`). DataSources match against this. |
| `timeframe_map` | `dict` | Yes | Maps framework timeframe strings (`"1m"`, `"1d"`, etc.) to provider-specific values. |
| `data_provider_identifier` | `str` | Yes | Unique identifier for this provider type. |

### Methods to Override

#### `_download_ohlcv()` (required)

```python
def _download_ohlcv(
    self,
    symbol: str,
    time_frame,
    start_date: datetime,
    end_date: datetime,
) -> pl.DataFrame:
```

Downloads OHLCV data from your external API. Must return a Polars DataFrame with columns `Datetime`, `Open`, `High`, `Low`, `Close`, `Volume`. The `Datetime` column must be timezone-aware UTC.

Use `self._get_provider_interval()` to get the mapped interval value from `timeframe_map`.

Use `self._get_api_key()` to retrieve the API key from the configured `MarketCredential`.

#### `_validate_symbol()` (optional)

```python
def _validate_symbol(self, data_source: DataSource) -> bool:
```

Called during `has_data()` to validate whether the provider supports the requested symbol. Defaults to returning `True`. Override this if your API provides a way to verify symbol availability.

#### `_storage_file_suffix()` (optional)

```python
def _storage_file_suffix(self) -> str:
```

Returns the suffix used for cached CSV file names. Defaults to `market_name.lower()`. Override if you need a different naming convention.

### Inherited Methods (no override needed)

These are handled automatically by the base class:

- `has_data()` — checks market name, timeframe support, storage cache, and calls `_validate_symbol()`
- `get_data()` — resolves date ranges, checks cache, calls `_download_ohlcv()`, handles storage
- `prepare_backtest_data()` — downloads full range and caches for backtesting
- `get_backtest_data()` — slices cached data by backtest index date and window
- `copy()` — creates a dedicated provider instance for a matched DataSource
- `get_number_of_data_points()` — calculates expected data points for a date range
- `get_missing_data_dates()` — returns dates with missing data

## Creating a Fully Custom Data Provider

If you need to provide non-OHLCV data or need complete control, extend `DataProvider` directly. You must implement all abstract methods:

```python
from investing_algorithm_framework import DataProvider, DataType, DataSource

class CustomSentimentDataProvider(DataProvider):
    data_type = DataType.CUSTOM_DATA
    data_provider_identifier = "sentiment_provider"

    def has_data(self, data_source, start_date=None, end_date=None):
        """Return True if this provider can serve the data source."""
        return (
            data_source.data_type == "CUSTOM_DATA"
            and data_source.market == "SENTIMENT_API"
        )

    def get_data(self, date=None, start_date=None, end_date=None, save=False):
        """Fetch live data."""
        # Your API call here
        return {"sentiment_score": 0.75, "volume_buzz": 1.2}

    def prepare_backtest_data(
        self, backtest_start_date, backtest_end_date,
        fill_missing_data=False, show_progress=False,
    ):
        """Download and cache historical data for backtesting."""
        self.data = self._fetch_historical(
            backtest_start_date, backtest_end_date
        )

    def get_backtest_data(
        self, backtest_index_date, backtest_start_date=None,
        backtest_end_date=None, data_source=None,
    ):
        """Return data for a specific backtest date."""
        return self.data.get(backtest_index_date)

    def copy(self, data_source):
        """Create a new instance configured for this data source."""
        provider = CustomSentimentDataProvider()
        provider.symbol = data_source.symbol
        provider.market = data_source.market
        return provider

    def get_number_of_data_points(self, start_date, end_date):
        return 0

    def get_missing_data_dates(self, start_date, end_date):
        return []

    def get_data_source_file_path(self):
        return None
```

## Provider Priority

When multiple providers can serve the same DataSource, the framework picks the one with the lowest `priority` value:

```python
class PrimaryProvider(OHLCVDataProviderBase):
    market_name = "STOCKS"
    priority = 0  # highest priority (default)
    ...

class FallbackProvider(OHLCVDataProviderBase):
    market_name = "STOCKS"
    priority = 10  # lower priority, used as fallback
    ...
```

Custom providers added via `app.add_data_provider()` receive a default priority of `3`. Built-in providers have a priority of `0`.

## API Key Configuration

Providers that require authentication use `MarketCredential`:

```python
from investing_algorithm_framework import MarketCredential

app.add_market_credential(
    MarketCredential(
        market="MY_BROKER",       # must match provider's market_name
        api_key="your_api_key",
        secret_key="your_secret", # optional
    )
)
```

Inside your provider, call `self._get_api_key()` to retrieve the key. This reads from the `MarketCredential` whose `market` matches your provider's `market_name`.

API keys can also be configured via environment variables. `MarketCredential` automatically reads `{MARKET}_API_KEY` and `{MARKET}_SECRET_KEY`:

```bash
export MY_BROKER_API_KEY=your_api_key
export MY_BROKER_SECRET_KEY=your_secret
```

```python
# This will auto-read from MY_BROKER_API_KEY env var
app.add_market_credential(MarketCredential(market="MY_BROKER"))
```

## Storage and Caching

`OHLCVDataProviderBase` automatically caches downloaded data as CSV files. Files are named using the pattern:

```
{symbol}_{timeframe}_{suffix}.csv
```

For example: `AAPL_1d_my_broker.csv`

The storage directory is resolved in order:
1. `storage_directory` passed to the constructor
2. `storage_path` from the DataSource
3. `RESOURCE_DIRECTORY/data/` from the app config

To disable caching, don't configure a storage directory and don't set `save=True` on the DataSource.
