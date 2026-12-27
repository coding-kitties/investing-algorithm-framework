"""AAPL moving-average signals from SoSoValue daily closes. No orders.

Get a key at https://sosovalue.com/developer and set SOSO_API_KEY.
With the framework installed, run:
    python examples/framework_features/sosovalue_strategy.py
"""
import json
import os
from datetime import datetime, timedelta, timezone

import polars as pl

from investing_algorithm_framework import (
    DataSource, JSONURLDataProvider, Schedule, Signal, SignalSide, TimeUnit,
    TradingStrategy,
)


def daily_closes(text):
    page = json.loads(text)
    if str(page.get("code")) != "0" or page.get("warnings"):
        raise ValueError("Check SoSoValue access and candle coverage.")
    rows = [
        {"date": bar["trade_date"], "close": float(bar["close"])}
        for bar in page["data"]["candles"] if not bar.get("provisional")
    ]
    if not rows:
        raise ValueError("No finalized AAPL closes.")
    if len({row["date"] for row in rows}) != len(rows):
        raise ValueError("Expected one close per session.")
    return json.dumps(rows, allow_nan=False)


class MovingAverageCross(TradingStrategy):
    schedule = Schedule.every(1, TimeUnit.DAY)

    def generate_signals(self, context, data):
        close = data["aapl"]["close"]
        if len(close) < 6:
            return
        mean = close.rolling_mean(5)
        if close[-2] <= mean[-2] and close[-1] > mean[-1]:
            yield Signal("AAPL", SignalSide.OPEN_LONG)
        elif close[-2] >= mean[-2] and close[-1] < mean[-1]:
            yield Signal("AAPL", SignalSide.CLOSE_LONG)


if __name__ == "__main__":
    key = os.getenv("SOSO_API_KEY", "").strip()
    if not key:
        raise SystemExit("Set SOSO_API_KEY before running this example.")
    now = datetime.now(timezone.utc)
    start = now.date() - timedelta(days=29)
    source = DataSource.from_json_url(
        identifier="aapl",
        url=("https://openapi.sosovalue.com/openapi/v3/instruments/"
             "AAPL.US/candles?interval=1d&price_type=official_close"
             "&adjust=back&adjust_scope=split&order=asc"
             f"&from={start}&to={now.date()}&limit=30"),
        headers={"x-soso-api-key": key},
        pre_process=daily_closes, date_column="date", cache=False,
        # Model availability at the next UTC midnight for this example.
        post_process=lambda df: df.with_columns(
            available_at=pl.col("date") + pl.duration(days=1)
        ),
        availability_column="available_at", max_history_days=30,
    )
    strategy = MovingAverageCross(data_sources=[source])
    provider = JSONURLDataProvider().copy(source)
    bars = provider.get_backtest_data(backtest_index_date=now)
    if len(bars) < 6:
        raise SystemExit("The crossover needs six finalized AAPL closes.")
    signals = strategy.generate_signals(None, {"aapl": bars})
    print("AAPL", bars["date"][-1].date(),
          next((s.side.value for s in signals), "no crossover"))
