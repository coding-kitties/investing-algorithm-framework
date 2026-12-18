# AssetFeed data source examples

Two small scripts that read an HTTP JSON API with the framework's own
`DataSource.from_json_url()`. The data comes from
[AssetFeed](https://assetfeed.com/market-data/api): daily numbers per asset,
one value per UTC day.

| File | What it shows |
| --- | --- |
| [`asset_feed_sentiment_example.py`](asset_feed_sentiment_example.py) | The AssetFeed Sentiment Index of BTC (`kind=index`), from 0 (very bearish) to 100 (very bullish). |
| [`asset_feed_mentions_example.py`](asset_feed_mentions_example.py) | The number of posts that mention BTC each day (`kind=mentions`). |

Each script is self-contained. It builds one data source, reads it through
the framework's JSON data provider and prints the result. The code that is
specific to AssetFeed sits in the script itself:

* `parse_response` turns the API answer into `date` and `value` records and
  skips days without a value.
* `add_availability` adds `available_at`, the end of the UTC day. A value is
  only returned once its day is over, so today's value is never used.
* `make_window_validator` rejects a request outside the history window
  with a clear error, before any data is read.

## Run

You need your own AssetFeed API key. Set it as an environment variable, then
run a script from this folder:

```bash
export ASSETFEED_API_KEY=<your key>      # PowerShell: $env:ASSETFEED_API_KEY="<your key>"
cd examples/framework_features/asset_feed_data_source

python asset_feed_sentiment_example.py --days 30
python asset_feed_mentions_example.py --days 30
```

Without the key the script stops with an error that says what to set.

## Parameters

The API call is `GET https://api.assetfeed.com/api/v2/get_chart_data`, with
the key in the `X-Api-Token` header. All four query parameters are required:

| Parameter | In the scripts | Meaning |
| --- | --- | --- |
| `class` | `crypto` | Asset class. |
| `identifier` | `bitcoin` | The asset. |
| `kind` | `index` or `mentions` | Which series to read. This is the only difference between the two scripts. |
| `days` | `--days`, default 30 | Days of history, counting today: 3, 7, 14, 30, 90, 180 or 365, up to 365 days depending on your plan. |

`--start YYYY-MM-DD` is optional. It sets the first day to print and has to
be inside the `days` window.

## Notes

* The answer is a series of `{"date": ..., "value": ...}`. A day with no
  value, such as an index day with too few posts, is left out and listed as
  a day without a value. It is never filled in.
* The history is what AssetFeed holds now, not a replay of what it showed on
  a past day.
