"""Backtest the Trend-following EMA crossover strategy."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from investing_algorithm_framework import (
    App,
    BacktestDateRange,
    BacktestEngine,
    BacktestIndex,
    BacktestRunConfiguration,
    BacktestWindow,
    Study,
    Universe,
    create_app,
)

if __package__:
    from . import TrendFollowingStrategy
else:
    from ema_crossover_strategy import TrendFollowingStrategy


def main(
    *, app: App | None = None,
    daterange: BacktestDateRange | None = None,
    engine: BacktestEngine = BacktestEngine.VECTOR,
) -> BacktestIndex:
    """Run with CCXT, or pass an app configured with a local data provider."""
    if daterange is None:
        end = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0,
        ) - timedelta(days=1)
        daterange = BacktestDateRange(end - timedelta(days=365), end)

    study = Study(
        name="trend-following",
        universe=Universe(
            symbols=["BTC"],
            market="BITVAVO",
            trading_symbol="EUR",
        ),
        backtest_windows=[
            BacktestWindow(train_range=daterange),
        ],
        engines=[engine],
    )

    if app is None:
        app = create_app()
        app.add_market(
            market="BITVAVO", trading_symbol="EUR", initial_balance=1000,
        )
    app.add_strategy(TrendFollowingStrategy)
    backtests = app.run_backtest(
        strategy=TrendFollowingStrategy, study=study,
        run_configuration=BacktestRunConfiguration(
            n_workers=0, show_progress=False, use_checkpoints=False,
            continue_on_error=False,
        ),
    )
    backtest = next(backtests.iter_backtests())
    metrics = backtest.get_backtest_metrics(daterange, study=study.name)
    print(metrics)
    return backtests


if __name__ == "__main__":
    main()
