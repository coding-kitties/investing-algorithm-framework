# AssetFeed data source example

[`asset_feed_example.py`](asset_feed_example.py) is a dummy strategy that
reads two daily series for BTC from
[AssetFeed](https://assetfeed.com/market-data/api?utm_source=github&utm_medium=pr&utm_campaign=integrations&utm_content=investing-algorithm-framework)
through `DataSource.from_json_url()`: the sentiment index (0 = very bearish,
100 = very bullish) and the number of mentions. It prints the latest value of
each during an event-driven backtest and places no orders.

```bash
export ASSETFEED_API_KEY=<your key>
python examples/framework_features/asset_feed_data_source/asset_feed_example.py
```

* A value becomes visible only after its UTC day is over, so the backtest does
  not look ahead.
* `DAYS` sets the history to request. A backtest that starts earlier is
  rejected before any data is read. The newest value can be two days old.
* The history is what AssetFeed holds now, not a replay of what it showed on a
  past day.
