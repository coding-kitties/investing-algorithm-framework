"""Offline chart/table gallery. All default inputs are illustrative, not trades.

Run ``python -m examples.chart_and_tables.demo --no-browser`` from the repo.
Use ``--index PATH --ohlcv CSV`` to explore actual persisted backtests instead.
"""

import argparse
import json
import webbrowser
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd

from investing_algorithm_framework import (
    Backtest, BacktestDateRange, BacktestIndex,
    BacktestRun, BacktestWindow, create_backtest_metrics,
    create_calendar_returns_chart, create_correlation_chart,
    drawdown_chart, equity_chart, equity_drawdown_chart, backtest_table,
    create_monte_carlo_chart, create_orders_table, create_portfolio_chart,
    create_price_chart, create_protective_rules_table,
    create_return_distribution_chart, create_returns_chart,
    create_rolling_sharpe_chart, create_rolling_sortino_chart,
    create_rolling_volatility_chart, create_study_results_table, create_trades_table,
    create_window_chart, create_window_comparison_chart,
    create_window_correlation_chart, create_window_coverage_table,
    save_backtests_to_directory,
)
from investing_algorithm_framework.domain import (
    BacktestMetrics, BacktestMonteCarloTest, Order, PortfolioSnapshot,
    PositionSnapshot, Trade, TradeStopLoss, TradeTakeProfit,
)
from investing_algorithm_framework.analysis._chart_data import selected_runs


OUTPUT = Path(__file__).resolve().parent / "output"


def create_demo_data(output: Path) -> tuple[BacktestIndex, pd.DataFrame]:
    """Persist clearly synthetic two-engine, train/test examples locally."""
    dates = pd.date_range("2025-01-01", periods=180, freq="D", tz="UTC")
    t = np.arange(len(dates))
    close = 100 + .05 * t + 6 * np.sin(t / 7)
    previous = np.r_[close[0], close[:-1]]
    prices = pd.DataFrame({
        "Open": previous, "High": np.maximum(previous, close) + 1,
        "Low": np.minimum(previous, close) - 1, "Close": close,
        "Volume": 1000., "EMA20": pd.Series(close).ewm(span=20).mean().to_numpy(),
    }, index=dates)
    windows = [
        BacktestWindow(
            BacktestDateRange(dates[0], dates[89]), name="in-sample",
        ),
        BacktestWindow(
            BacktestDateRange(dates[0], dates[89]),
            test_range=BacktestDateRange(dates[90], dates[-1]),
            name="out-of-sample",
        ),
    ]
    backtests = []
    for strategy_index, name in enumerate(("Illustrative trend", "Illustrative swing")):
        runs_by_engine = {}
        for engine in ("vector", "event"):
            runs = []
            for window in windows:
                active = window.test_range or window.train_range
                bars = prices.loc[active.start_date:active.end_date]
                phase = np.arange(len(bars))
                equity = 10_000 * np.exp(
                    (.0006 + .0002 * strategy_index) * phase
                    + (.025 + .01 * strategy_index) * np.sin(phase / (5 + strategy_index))
                    - (.00003 * phase if engine == "event" else 0)
                )
                snapshots = [
                    PortfolioSnapshot(
                        created_at=date, total_value=float(value),
                        unallocated=float(value) * .4, cash_flow=0,
                        position_snapshots=[
                            PositionSnapshot(symbol="BTC", amount=10, cost=1000),
                            PositionSnapshot(symbol="ETH", amount=-2, cost=200),
                        ],
                    ) for date, value in zip(bars.index, equity)
                ]
                buy = Order(
                    "LIMIT", "BUY", 1, target_symbol="BTC", trading_symbol="USD",
                    created_at=bars.index[9], updated_at=bars.index[10],
                    price=float(bars.Close.iloc[10]), filled=1, remaining=0,
                    status="CLOSED", id="entry", order_fee=1,
                    order_fee_currency="USD",
                )
                sell = Order(
                    "LIMIT", "SELL", 1, target_symbol="BTC", trading_symbol="USD",
                    created_at=bars.index[29], updated_at=bars.index[30],
                    price=float(bars.Close.iloc[30]), filled=1, remaining=0,
                    status="CLOSED", id="exit", order_fee=1,
                    order_fee_currency="USD",
                )
                stop = TradeStopLoss(
                    trade_id="demo", percentage=5, sell_percentage=100,
                    open_price=buy.price, total_amount_trade=1,
                    created_at=buy.updated_at,
                )
                take = TradeTakeProfit(
                    trade_id="demo", percentage=5, sell_percentage=100,
                    open_price=buy.price, total_amount_trade=1,
                    created_at=buy.updated_at,
                )
                trade = Trade(
                    id="demo", orders=[buy, sell], target_symbol="BTC",
                    trading_symbol="USD", opened_at=buy.updated_at,
                    closed_at=sell.updated_at, open_price=buy.price, amount=1,
                    available_amount=0, remaining=0, filled_amount=1,
                    cost=buy.price, status="CLOSED", total_fees=2,
                    net_gain=sell.price - buy.price - 2,
                    stop_losses=[stop], take_profits=[take],
                )
                run = BacktestRun(
                    backtest_window=window, initial_unallocated=10_000,
                    portfolio_snapshots=snapshots, orders=[buy, sell],
                    trades=[trade],
                )
                run.backtest_metrics = create_backtest_metrics(run, 0)
                runs.append(run)
            runs_by_engine[engine] = runs
        backtest = Backtest(
            name, vector_runs=runs_by_engine["vector"],
            event_runs=runs_by_engine["event"],
        )
        for engine, runs in runs_by_engine.items():
            slot = backtest.get_study("default").get_engine(engine)
            slot.monte_carlo_tests = [
                BacktestMonteCarloTest(
                    backtest_window=run.backtest_window,
                    real_metrics=run.backtest_metrics,
                    permutated_metrics=[
                        BacktestMetrics(
                            backtest_window=run.backtest_window,
                            sharpe_ratio=float(value),
                        ) for value in np.random.default_rng(42).normal(0, .8, 100)
                    ],
                ) for run in runs
            ]
        backtest.regenerate_summaries()
        backtests.append(backtest)
    output.mkdir(parents=True, exist_ok=True)
    prices.rename_axis("Datetime").reset_index().to_csv(output / "prices.csv", index=False)
    save_backtests_to_directory(
        backtests, output / "backtests", workers=1,
    )
    return BacktestIndex.open(output / "backtests"), prices


def build_views(
    index: BacktestIndex, prices: pd.DataFrame | None = None, *, symbol="BTC",
):
    """Use the same filtered index for every chart and table.

    Only the gallery materializes a small selected set to construct every
    view at once. Standalone summary tables operate on index rows directly.
    """
    runs = list(selected_runs(index))
    if not runs:
        raise ValueError("The index has no matching runs.")
    daterange = BacktestDateRange(
        min(item[-1].backtest_start_date for item in runs),
        max(item[-1].backtest_end_date for item in runs),
    )
    owners = [item[1].algorithm_id for item in runs]
    views = []

    def add(name, build, mode, run=None, view_owners=owners):
        entry = {"name": name, "mode": mode, "run": run, "owners": view_owners}
        try:
            entry["spec"] = build().to_dict()
        except ValueError as exc:
            entry["error"] = str(exc)
        views.append(entry)

    add("Layered equity", lambda: equity_chart(index, daterange), "lines")
    add("Equity and drawdown", lambda: equity_drawdown_chart(index, daterange), "lines")
    if prices is not None:
        add("Equity with price benchmark", lambda: equity_chart(
            index, daterange, benchmark=prices.Close,
            benchmark_label="Supplied close-price benchmark",
        ), "lines", view_owners=owners + ["__benchmark__"])
    add("Drawdown", lambda: drawdown_chart(index), "lines")
    for metric, builder in (
        ("sharpe", create_rolling_sharpe_chart),
        ("sortino", create_rolling_sortino_chart),
        ("volatility", create_rolling_volatility_chart),
    ):
        add(f"Rolling {metric}", lambda builder=builder: builder(index), "lines")
    add("Monthly returns", lambda: create_returns_chart(index), "panels")
    add("Yearly returns", lambda: create_returns_chart(index, period="yearly"), "panels")
    add("Return distribution", lambda: create_return_distribution_chart(index), "panels")
    add("Strategy correlation", lambda: create_correlation_chart(index), "correlation")
    add("Window comparison", lambda: create_window_comparison_chart(index), "categories")
    for name, builder in (
        ("Summary metrics", backtest_table), ("Trades", create_trades_table),
        ("Orders vs fills", create_orders_table),
        ("Protective rules", create_protective_rules_table),
        ("Study results", create_study_results_table),
        ("Window coverage", create_window_coverage_table),
    ):
        add(name, lambda builder=builder: builder(index), "table")
    add("Run metrics", lambda: backtest_table(index, level="run"), "table")
    for label, backtest, study, engine, run in runs:
        detail = index.filter(
            lambda row: row["algorithm_id"] == backtest.algorithm_id
            and (pd.isna(row.get("engine_type")) or row["engine_type"] == engine),
            study=study,
        ).filter(
            window=backtest.get_runs(engine, study=study).index(run),
        )
        add("Calendar returns", lambda: create_calendar_returns_chart(
            detail,
        ), "single", label)
        for view in ("cash", "allocation", "exposure", "contribution"):
            add(f"Portfolio {view}", lambda view=view: create_portfolio_chart(
                detail, view=view,
            ), "single", label)
        add("Monte Carlo", lambda: create_monte_carlo_chart(
            detail,
        ), "single", label)
        if prices is not None:
            add("Candles and activity", lambda: create_price_chart(
                detail, prices, symbol=symbol,
                indicators=["EMA20"] if "EMA20" in prices else (),
            ), "single", label)
            add("Window timeline", lambda: create_window_chart(
                detail, prices,
            ), "single", label)
            add("Window asset correlation", lambda: create_window_correlation_chart(
                detail, {symbol: prices},
            ), "single", label)
    return {
        "strategies": list(dict.fromkeys(owners)),
        "runs": [{"label": item[0], "strategy": item[1].algorithm_id} for item in runs],
        "views": views,
    }


def gallery_html(data: dict) -> str:
    """One offline HTML file; changing selection rebuilds the displayed spec."""
    template = Path(__file__).with_name("gallery.html").read_text(encoding="utf-8")
    payload = {
        **data,
        "renderer": files("finterion_charts").joinpath(
            "_static", "embed.html",
        ).read_text(encoding="utf-8"),
    }
    return template.replace(
        "/*__GALLERY_DATA__*/ null",
        json.dumps(payload, allow_nan=False).replace("<", "\\u003c"),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, help="Existing BacktestIndex directory.")
    parser.add_argument("--ohlcv", type=Path, help="CSV with Datetime, Open/High/Low/Close/Volume.")
    parser.add_argument("--symbol", default="BTC", help="Target symbol for the candle view.")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.index is None:
        index, prices = create_demo_data(args.output)
    else:
        index, prices = BacktestIndex.open(args.index), None
    if args.ohlcv is not None:
        prices = pd.read_csv(args.ohlcv)
        prices.index = pd.to_datetime(prices.pop("Datetime"), utc=True)
    data = build_views(index, prices, symbol=args.symbol)
    path = (args.output / "gallery.html").resolve()
    path.write_text(gallery_html(data), encoding="utf-8")
    print(f"Offline chart/table gallery: {path}")
    if not args.no_browser and not webbrowser.open(path.as_uri()):
        raise RuntimeError(f"Could not open a browser. Open {path} manually.")
    return path


if __name__ == "__main__":
    main()
