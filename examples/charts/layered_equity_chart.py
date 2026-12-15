# %% Setup: run this cell first in VS Code's Python Interactive Window.
"""Compare a basic RSI/EMA strategy with two multi-indicator strategies.

Run from the repository root with PyIndicators installed::

    python -m examples.charts.layered_equity_chart

The benchmark is ^GSPC, not a dividend-adjusted SPY investment. It uses
native index returns without EUR/USD conversion. Loading prices needs
internet access; displaying the resulting chart does not.

The default backtest uses real BTC/EUR candles downloaded/cached via CCXT.
Each strategy runs independently with EUR 10,000 and a 0.25% fee per fill.
The baseline buys rare oversold rebounds; the advanced profiles combine
EMA trend, MACD momentum,
RSI recovery, Bollinger re-entry and an ATR volatility filter. They illustrate
more frequent, event-based entries, not a guarantee of profitable trading.
"""
from datetime import datetime, timedelta, timezone
import argparse
from importlib import import_module
from pathlib import Path
import webbrowser

import pandas as pd

from investing_algorithm_framework import (
    RESOURCE_DIRECTORY,
    BacktestDateRange,
    BacktestEngine,
    BacktestIndex,
    BacktestRunConfiguration,
    BacktestWindow,
    DataProvider,
    ExecutionConfig,
    Study,
    TradingCost,
    Universe,
    create_app,
    create_layered_equity_chart,
    download_v2,
)
from investing_algorithm_framework.app.reporting.charts._finterion_render \
    import render_chart_html


# Numbered example directories require importlib rather than import syntax.
_trend_strategies = import_module(
    "examples.algorithm_examples.strategies_showcase.01_trend_following"
)
RSIEMAStrategy = _trend_strategies.RSIEMAStrategy
TrendPullbackStrategy = _trend_strategies.TrendPullbackStrategy


RESOURCE_PATH = Path(__file__).resolve().parent / "resources"
START = datetime(2025, 1, 1, tzinfo=timezone.utc)
BAR = timedelta(hours=2)
WARMUP_BARS = 50
N_BARS = 650
DATE_RANGE = BacktestDateRange(
    start_date=START,
    end_date=START + (N_BARS - WARMUP_BARS - 1) * BAR,
)


def generate_backtests(
    resource_directory: Path = RESOURCE_PATH,
    data_provider: DataProvider | None = None,
) -> BacktestIndex:
    """Compare the baseline with responsive and balanced advanced profiles.

    Pass another directory to isolate generated files. The returned index
    references those files, so keep the directory until analysis is finished.
    By default CCXT prepares real market history, including indicator warmup.
    Pass a local data provider to use your own candles instead. Errors
    propagate instead of silently omitting a failed strategy.
    """
    resource_directory = resource_directory.resolve()
    resource_directory.mkdir(parents=True, exist_ok=True)
    app = create_app(config={RESOURCE_DIRECTORY: str(resource_directory)})
    if data_provider is not None:
        app.add_data_provider(data_provider)
    app.add_market(
        market="BITVAVO", trading_symbol="EUR", initial_balance=10_000,
    )
    strategies = [
        RSIEMAStrategy(
            ema_period=10,
            rsi_period=21,
            take_profit_percentage=12,
            stop_loss_percentage=6,
        ),
        TrendPullbackStrategy(
            fast_ema_period=5, slow_ema_period=15, rsi_period=7,
            take_profit_percentage=2.5,
            stop_loss_percentage=1.5,
            rsi_recovery_level=45,
            cooldown_bars=2,
        ),
        TrendPullbackStrategy(
            fast_ema_period=10,
            slow_ema_period=30,
            rsi_period=14,
            take_profit_percentage=4,
            stop_loss_percentage=2.5,
            rsi_recovery_level=50,
            cooldown_bars=3,
        ),
    ]
    study = Study(
        name="Sample Backtest",
        universe=Universe(
            symbols=["BTC"], market="BITVAVO", trading_symbol="EUR",
        ),
        execution_config=ExecutionConfig(trading_costs=[
            TradingCost(symbol="BTC", fee_percentage=0.25),
        ]),
        backtest_windows=[
            BacktestWindow(
                train_range=DATE_RANGE,
                name=(
                    f"window_{DATE_RANGE.start_date}_{DATE_RANGE.end_date}"
                ),
            ),
        ],
        engines=[BacktestEngine.EVENT_DRIVEN],
    )

    return app.run_backtest(
        strategies=strategies,
        study=study,
        run_configuration=BacktestRunConfiguration(
            n_workers=0,
            show_progress=True,
            use_checkpoints=False,
            continue_on_error=False,
            fill_missing_data=True,
        ),
    )


def load_sp500_prices(daterange: BacktestDateRange) -> pd.Series:
    """Use download_v2 for daily ^GSPC closes and a reference before range.

    Daily session dates are marked at 16:00 America/New_York, then converted
    to UTC. This respects daylight saving time and does not expose a close
    before the regular session ends. On early-close days this conservatively
    delays the quote until 16:00. The chart carries completed quotes through
    holidays/weekends; it does not backfill prices from the future.
    """
    result = download_v2(
        symbol="^GSPC", market="YAHOO", time_frame="1d",
        start_date=(
            pd.Timestamp(daterange.start_date).normalize().to_pydatetime()
            - timedelta(days=7)
        ),
        end_date=pd.Timestamp(daterange.end_date).normalize().to_pydatetime(),
        warmup_window=0, pandas=True, save=False,
    )
    history = result.data

    if not isinstance(history, pd.DataFrame):
        raise TypeError("S&P 500 benchmark download must return a DataFrame.")

    if history.empty:
        raise ValueError("Yahoo returned no S&P 500 benchmark history.")

    if not isinstance(history.index, pd.DatetimeIndex):
        raise ValueError("S&P 500 history must have a DatetimeIndex.")

    closes = (
        history.index.tz_localize(None).normalize() + pd.Timedelta(hours=16)
    ).tz_localize("America/New_York").tz_convert("UTC")

    return pd.Series(
        history["Close"].to_numpy(), index=closes, name="S&P 500 (^GSPC)",
    )


def main(
    normalize: bool = True, sp500: bool = False, *,
    inline: bool = False, open_browser: bool = True,
):
    """Overlay normalized curves, or original balances with normalize=False."""
    if sp500 and not normalize:
        raise ValueError("Benchmark overlays require normalize=True.")
    benchmark = load_sp500_prices(DATE_RANGE) if sp500 else None
    backtests_index = generate_backtests()
    chart = create_layered_equity_chart(
        backtests_index,
        DATE_RANGE,
        normalize=normalize,
        benchmark=benchmark,
        benchmark_label="S&P 500 (^GSPC)",
    )
    if inline:
        return chart.display_in_jupyter()
    chart_path = backtests_index.directory / "layered_equity_chart.html"
    chart_path.write_text(
        '<!doctype html><html><head><meta charset="utf-8">'
        '<title>Layered Equity Chart</title></head><body style="margin:0">'
        + render_chart_html(chart, height=600)
        + '</body></html>',
        encoding="utf-8",
    )

    if open_browser and not webbrowser.open(chart_path.as_uri()):
        raise RuntimeError(
            f"Could not open a browser. Open {chart_path} manually."
        )


# %% Display: inline in the Interactive Window; browser from the terminal.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--absolute-equity", action="store_true")
    parser.add_argument("--sp500", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    if options.absolute_equity and options.sp500:
        parser.error(
            "--sp500 requires normalized equity, not --absolute-equity"
        )
    main(
        normalize=not options.absolute_equity, sp500=options.sp500,
        open_browser=not options.no_browser,
    )
