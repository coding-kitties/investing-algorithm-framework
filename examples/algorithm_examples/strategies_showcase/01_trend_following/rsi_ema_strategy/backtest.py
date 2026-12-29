"""Backtest the RSI/EMA confluence strategy."""

from datetime import datetime, timedelta, timezone

from investing_algorithm_framework import (
    App, BacktestDateRange, BacktestEngine, BacktestIndex,
    BacktestRunConfiguration, BacktestWindow, Study, Universe, create_app,
)

if __package__:
    from . import RSIEMAStrategy
else:
    from strategy import RSIEMAStrategy


def main(
    *, app: App | None = None,
    daterange: BacktestDateRange | None = None,
    engine: BacktestEngine = BacktestEngine.EVENT_DRIVEN,
) -> BacktestIndex:
    """Run with CCXT, or pass an app configured with a local data provider."""
    if daterange is None:
        end = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0,
        ) - timedelta(days=1)
        daterange = BacktestDateRange(end - timedelta(days=365), end)
    strategy = RSIEMAStrategy(
        ema_period=10, rsi_period=21,
        take_profit_percentage=12, stop_loss_percentage=6,
    )
    study = Study(
        name="rsi-ema",
        universe=Universe(
            symbols=["BTC"], market="BITVAVO", trading_symbol="EUR",
        ),
        backtest_windows=[BacktestWindow(train_range=daterange)],
        engines=[engine],
    )
    if app is None:
        app = create_app()
        app.add_market(
            market="BITVAVO", trading_symbol="EUR", initial_balance=1000,
        )
    app.add_strategy(strategy)
    backtests = app.run_backtest(
        strategy=strategy, study=study,
        run_configuration=BacktestRunConfiguration(
            n_workers=0, show_progress=False, use_checkpoints=False,
            continue_on_error=False,
        ),
    )
    backtest = next(backtests.iter_backtests())
    print(backtest.get_backtest_metrics(daterange, study=study.name))
    return backtests


if __name__ == "__main__":
    main()
