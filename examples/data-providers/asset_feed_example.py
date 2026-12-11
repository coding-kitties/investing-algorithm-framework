"""
Uses AssetFeed crowd attention and mood next to OHLCV data in a strategy.

The strategy reads the Sentiment Index of BTC (0 = very bearish, 100 = very
bullish) and the daily mention count. It opens a long position when the last
finished day is bullish and closes it when the mood turns. It only shows how
to read the data and is not a trading recommendation.

Set ASSETFEED_API_KEY first. Get a key at
https://assetfeed.com/market-data/api. The data is daily and AssetFeed keeps
the last 365 days, so a backtest has to start inside that window.
"""
import os
from datetime import datetime, timedelta, timezone

from quantrig_asset_feed import AssetFeedDataProvider
from quantrig_asset_feed._framework import DataSource, DataType

try:
    from quantrig import (
        BacktestDateRange,
        BacktestEngine,
        BacktestWindow,
        PositionSize,
        Schedule,
        Signal,
        SignalSide,
        Study,
        TimeUnit,
        TradingStrategy,
        Universe,
        create_app,
    )
except ImportError:
    from investing_algorithm_framework import (
        BacktestDateRange,
        BacktestEngine,
        BacktestWindow,
        PositionSize,
        Schedule,
        Signal,
        SignalSide,
        Study,
        TimeUnit,
        TradingStrategy,
        Universe,
        create_app,
    )

FEEDS = {
    "btc_mentions": {"symbol": "BTC", "kind": "mentions"},
    "btc_mood": {"symbol": "BTC", "kind": "index"},
}


def asset_feed_sources():
    return [
        DataSource(
            identifier=identifier,
            data_provider_identifier="asset_feed",
            data_type=DataType.CUSTOM,
            symbol=feed["symbol"],
        )
        for identifier, feed in FEEDS.items()
    ]


class MoodStrategy(TradingStrategy):
    """Long while the last finished day is bullish."""
    schedule = Schedule.every(1, TimeUnit.DAY)
    position_sizes = [PositionSize(symbol="BTC", percentage_of_portfolio=20.0)]

    def __init__(
        self,
        algorithm_id: str = "asset_feed_mood",
        buy_above: float = 55,
        sell_below: float = 45,
    ):
        self.buy_above = buy_above
        self.sell_below = sell_below
        super().__init__(algorithm_id=algorithm_id, symbols=["BTC"])
        self.data_sources.append(
            DataSource(
                identifier="btc_eur_1d",
                data_type="OHLCV",
                market="BITVAVO",
                symbol="BTC/EUR",
                time_frame="1d",
                warmup_window=1,
            )
        )
        self.data_sources.extend(asset_feed_sources())

    def generate_signals(self, context, data):
        mood = data["btc_mood"]

        if len(mood) == 0:
            return

        last_index = mood["value"][-1]

        if last_index >= self.buy_above:
            yield Signal(
                symbol="BTC", side=SignalSide.OPEN_LONG, source="asset_feed"
            )
        elif last_index <= self.sell_below:
            yield Signal(
                symbol="BTC", side=SignalSide.CLOSE_LONG, source="asset_feed"
            )


def main():
    app = create_app(name="asset_feed_example")
    app.add_market(market="BITVAVO", trading_symbol="EUR", initial_balance=1000)
    app.add_data_provider(
        AssetFeedDataProvider(
            api_key=os.environ["ASSETFEED_API_KEY"], feeds=FEEDS
        )
    )
    end = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(days=1)
    window = BacktestWindow(
        train_range=BacktestDateRange(
            start_date=end - timedelta(days=60), end_date=end
        )
    )
    study = Study(
        universe=Universe(market="BITVAVO", trading_symbol="EUR"),
        backtest_windows=[window],
        engines=[BacktestEngine.EVENT_DRIVEN],
    )
    app.run_backtest(strategy=MoodStrategy(), study=study)


if __name__ == "__main__":
    main()
