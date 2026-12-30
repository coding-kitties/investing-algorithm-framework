"""Replay AAPL daily closes without placing orders.

Set SOSO_API_KEY from https://sosovalue.com/developer and run:
    python examples/framework_features/sosovalue_strategy.py
"""
import json
import os
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPSConnection
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from investing_algorithm_framework import (
    BacktestDateRange, BacktestRunConfiguration, BacktestWindow, DataSource,
    JSONURLDataProvider, Schedule, Study, TimeUnit, TradingStrategy, Universe,
    create_app,
)


def daily_closes(start, end):
    key = os.getenv("SOSO_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isprintable():
        raise SystemExit("Set SOSO_API_KEY before running this example.")
    path = ("/openapi/v3/instruments/AAPL.US/candles?interval=1d"
            "&price_type=official_close&adjust=back&adjust_scope=split"
            f"&from={start.date()}&to={end.date()}&order=asc&limit=30")
    # Keep the key out of redirects, strategy metadata and saved results.
    with closing(HTTPSConnection("openapi.sosovalue.com", timeout=15)) as conn:
        conn.request("GET", path, headers={"x-soso-api-key": key})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"SoSoValue HTTP {response.status}")
        page = json.load(response)
    if str(page.get("code")) != "0" or page.get("warnings"):
        raise ValueError("Check SoSoValue access and candle coverage.")
    rows = [
        {"date": bar["trade_date"], "close": float(bar["close"])}
        for bar in page["data"]["candles"] if not bar.get("provisional")
    ]
    if len(rows) < 6 or len({r["date"] for r in rows}) != len(rows):
        raise ValueError("Expected at least six distinct AAPL sessions.")
    return json.dumps(rows, allow_nan=False)


class MovingAverageCross(TradingStrategy):
    schedule = Schedule.every(1, TimeUnit.DAY)
    last_seen = None

    def run_strategy(self, context, data):
        bars = data["aapl"]
        if len(bars) < 6 or bars["date"][-1] == self.last_seen:
            return
        self.last_seen = bars["date"][-1]
        close = bars["close"]
        mean = close.rolling_mean(5)
        direction = "no crossover"
        if close[-2] <= mean[-2] and close[-1] > mean[-1]:
            direction = "crossed above"
        elif close[-2] >= mean[-2] and close[-1] < mean[-1]:
            direction = "crossed below"
        print("AAPL", self.last_seen.date(), direction)


if __name__ == "__main__":
    end = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=29)
    with TemporaryDirectory() as folder:
        snapshot = Path(folder).resolve() / "aapl.json"
        snapshot.write_text(daily_closes(start, end), encoding="utf-8")
        source = DataSource.from_json_url(
            identifier="aapl", url=snapshot.as_uri(), cache=False,
            date_column="date", availability_column="available_at",
            # Model availability at the next UTC midnight.
            post_process=lambda df: df.with_columns(
                available_at=pl.col("date") + pl.duration(days=1)
            ),
        )
        app = create_app()
        app.add_data_provider(JSONURLDataProvider())
        app.add_market(market="NASDAQ", trading_symbol="USD",
                       initial_balance=1000)
        app.run_backtest(
            strategy=MovingAverageCross(data_sources=[source]),
            study=Study(
                universe=Universe(key="aapl", symbols=["AAPL"],
                                  market="NASDAQ", trading_symbol="USD"),
                initial_capital=1000,
                backtest_windows=[BacktestWindow(
                    train_range=BacktestDateRange(start, end))],
            ),
            run_configuration=BacktestRunConfiguration(
                continue_on_error=False, use_checkpoints=False),
        )
