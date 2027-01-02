# AssetFeed

This [daily BTC/EUR backtest](./example.py) combines Bitvavo prices with
Bitcoin sentiment and mention counts from AssetFeed.

## Requirements

Set your AssetFeed API key before running [example.py](./example.py):

```bash
export ASSETFEED_API_KEY="your-key-here"
```

## Usage

From the repository root, run:

```bash
python examples/data_providers/asset_feed/example.py
```

RSI(14) at or below 30 earns the one point needed for entry. Two AssetFeed
gates block entry if sentiment is below 60 or mentions are below 100.
Neither gate contributes points, so strong sentiment alone cannot trigger
a trade. The exit card uses only RSI(14) at or above 70.