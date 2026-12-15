import importlib
from pathlib import Path
import socket
import subprocess
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from investing_algorithm_framework import (
    RESOURCE_DIRECTORY, BacktestDateRange, BacktestEngine,
    CCXTOHLCVDataProvider, CSVOHLCVDataProvider, ConfluenceScoringStrategy,
    create_app,
)


PACKAGE = (
    "examples.algorithm_examples.strategies_showcase.01_trend_following"
)
EXAMPLES = [
    ("ema_crossover_strategy", "TrendFollowingStrategy", {}, "2h"),
    ("rsi_ema_strategy", "RSIEMAStrategy", {
        "ema_period": 10, "rsi_period": 21,
        "take_profit_percentage": 12, "stop_loss_percentage": 6,
    }, "2h"),
    ("trend_pullback", "TrendPullbackStrategy", {}, "2h"),
]


def candles(frequency):
    bars = np.arange(300)
    noise = np.cumsum(
        np.random.default_rng(42).normal(0, .005, len(bars)),
    )
    close = 100 * np.exp(.0002 * bars + .03 * np.sin(bars / 20) + noise)
    close = np.concatenate([
        close, np.linspace(close[-1], 60, 55), np.linspace(60, 70, 10),
        np.linspace(70, 50, 20), np.linspace(50, 90, 25),
    ])
    previous = np.concatenate(([close[0]], close[:-1]))
    return pd.DataFrame({
        "Open": previous,
        "High": np.maximum(previous, close) * 1.003,
        "Low": np.minimum(previous, close) * .997,
        "Close": close,
        "Volume": 1000.,
    }, index=pd.date_range(
        "2025-01-01", periods=len(close), freq=frequency, tz="UTC",
    ))


@pytest.mark.parametrize("folder,class_name,parameters,frequency", EXAMPLES)
def test_real_confluence_signals_are_causal(
    folder, class_name, parameters, frequency,
):
    module = importlib.import_module(f"{PACKAGE}.{folder}")
    strategy = getattr(module, class_name)(**parameters)
    assert isinstance(strategy, ConfluenceScoringStrategy)
    frame = candles(frequency)
    original = frame.copy()
    identifier = strategy.data_sources[0].identifier

    def masks(data):
        return {
            signal.source: signal.series
            for signal in strategy.generate_signal_series({identifier: data})
            if signal.source
        }

    full = masks(frame)
    prefix = masks(frame.iloc[:250])
    assert full["long_entry"].any()
    assert full["long_exit"].any()
    for name in ("long_entry", "long_exit"):
        pd.testing.assert_series_equal(
            full[name].loc[prefix[name].index], prefix[name],
        )
    pd.testing.assert_frame_equal(frame, original)


@pytest.mark.parametrize("frequency", ["2h", "1d"])
def test_ema_cards_preserve_one_bar_crossover_events_after_warmup(frequency):
    module = importlib.import_module(f"{PACKAGE}.ema_crossover_strategy")
    strategy = module.TrendFollowingStrategy(
        **({"time_frame": frequency} if frequency == "1d" else {})
    )
    assert strategy.data_sources[0].time_frame.equals(frequency)
    assert strategy.schedule.step() == pd.Timedelta(frequency)
    frame = candles(frequency)
    prepared = strategy._prepare(frame)
    masks = {
        signal.source: signal.series
        for signal in strategy.generate_signal_series({
            strategy.data_sources[0].identifier: frame,
        })
        if signal.source
    }
    ready = pd.Series(
        np.arange(len(frame)) >= max(
            strategy.fast_period, strategy.slow_period,
        ), index=frame.index,
    )
    for name, column in (("long_entry", "x_up"), ("long_exit", "x_dn")):
        expected = (ready & prepared[column].astype(bool)).shift(
            1, fill_value=False,
        )
        pd.testing.assert_series_equal(
            masks[name], expected, check_names=False,
        )


@pytest.mark.parametrize("folder,class_name,parameters,frequency", EXAMPLES)
@pytest.mark.parametrize(
    "engine", [BacktestEngine.VECTOR, BacktestEngine.EVENT_DRIVEN],
)
def test_runners_complete_real_offline_backtests(
    tmp_path, folder, class_name, parameters, frequency, engine,
):
    runner = importlib.import_module(f"{PACKAGE}.{folder}.backtest")
    strategy = getattr(runner, class_name)(**parameters)
    source = strategy.data_sources[0]
    frame = candles(frequency)
    csv = tmp_path / "candles.csv"
    frame.to_csv(csv, index_label="Datetime")
    app = create_app(config={RESOURCE_DIRECTORY: str(tmp_path)})
    app.add_market(
        market="BITVAVO", trading_symbol="EUR", initial_balance=1000,
    )
    app.add_data_provider(CSVOHLCVDataProvider(
        storage_path=str(csv), symbol="BTC/EUR", market="BITVAVO",
        time_frame=source.time_frame, warmup_window=source.warmup_window,
    ), priority=1)
    daterange = BacktestDateRange(frame.index[80], frame.index[-1])
    with patch.object(
        socket.socket, "connect",
        side_effect=AssertionError("Unexpected network access"),
    ), patch.object(CCXTOHLCVDataProvider, "has_data", return_value=False):
        index = runner.main(app=app, daterange=daterange, engine=engine)
    backtests = list(index.iter_backtests())
    assert len(backtests) == 1
    run = backtests[0].get_backtest_run(daterange)
    assert run.backtest_metrics is not None
    assert run.get_trades()
    if folder == "ema_crossover_strategy":
        entry = run.get_trades()[0].orders[0]
        assert entry.amount * entry.price == pytest.approx(1000 * .20)
    assert any(trade.closed_at is not None for trade in run.get_trades())
    assert len(run.backtest_metrics.equity_curve) >= 2
    assert all(
        np.isfinite(value) for value, _ in run.backtest_metrics.equity_curve
    )


@pytest.mark.parametrize("folder,class_name,parameters,frequency", EXAMPLES)
def test_direct_script_imports(folder, class_name, parameters, frequency):
    module = importlib.import_module(f"{PACKAGE}.{folder}.backtest")
    result = subprocess.run(
        [
            sys.executable, "-c",
            "import runpy; "
            "runpy.run_path('backtest.py', run_name='showcase_import')",
        ],
        cwd=Path(module.__file__).parent,
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
