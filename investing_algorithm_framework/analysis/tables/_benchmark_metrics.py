"""Price-only comparisons for backtest metric tables."""

from typing import Iterable, Literal

import pandas as pd

from investing_algorithm_framework.domain import Backtest, BacktestRun, PortfolioSnapshot
from investing_algorithm_framework.domain.backtesting.combine_backtests import (
    generate_backtest_summary_metrics,
)
from investing_algorithm_framework.services.metrics.generate import (
    create_backtest_metrics,
)


_PRICE_METRICS = (
    "total_net_gain", "total_net_gain_percentage", "cagr", "sharpe_ratio",
    "sortino_ratio", "calmar_ratio", "max_drawdown", "annual_volatility",
)
_SUMMARY_PRICE_METRICS = (
    *_PRICE_METRICS,
    "duration_weighted_mean_window_cagr",
    "duration_weighted_mean_window_sharpe_ratio",
    "duration_weighted_mean_window_sortino_ratio",
    "duration_weighted_mean_window_calmar_ratio",
    "worst_window_max_drawdown",
    "duration_weighted_mean_window_annual_volatility",
    "capital_weighted_window_return",
    "median_window_return", "worst_window_return", "best_window_return",
    "window_count_evaluated", "window_count_expected", "mean_window_duration_days",
)


def _price_run_metrics(quotes: pd.Series, run: BacktestRun, risk_free_rate: float):
    start, end = run.backtest_start_date, run.backtest_end_date
    observed = quotes.loc[(quotes.index > start) & (quotes.index <= end)]
    opening = quotes.asof(start)
    if pd.isna(opening) or observed.empty:
        return None
    equity = pd.concat([pd.Series([opening], index=[start]), observed]) / opening
    if equity.index[-1] < end:
        equity.loc[end] = equity.iloc[-1]
    reference = BacktestRun(
        backtest_window=run.backtest_window,
        initial_unallocated=1.0,
        portfolio_snapshots=[
            PortfolioSnapshot(created_at=time, total_value=float(value), cash_flow=0.0)
            for time, value in equity.items()
        ],
    )
    return create_backtest_metrics(reference, risk_free_rate, list(_PRICE_METRICS))


def _price_benchmark_records(
    quotes: dict[str, pd.Series],
    runs: Iterable[tuple[str, Backtest, str, str, BacktestRun]],
    level: Literal["summary", "run"],
    *, include_universe: bool,
):
    scopes = {}
    for _, backtest, study, engine, run in runs:
        rate = backtest.get_study(study).risk_free_rate or 0.0
        windows = scopes.setdefault((study, engine, rate), {})
        windows.setdefault((run.backtest_start_date, run.backtest_end_date), run)
    for label, series in quotes.items():
        for (study, engine, rate), windows in scopes.items():
            per_window = [
                (run, _price_run_metrics(series, run, rate))
                for run in windows.values()
            ]
            if level == "summary":
                valid = [metrics for _, metrics in per_window if metrics is not None]
                summary = generate_backtest_summary_metrics(
                    valid,
                    expected_window_count=len(windows),
                )
                names = [label, study, engine] + ([None] if include_universe else [])
                values = {attribute: getattr(summary, attribute)
                          for attribute in _SUMMARY_PRICE_METRICS}
                missing = [
                    index for index, (_, metrics) in enumerate(per_window)
                    if metrics is None
                ]
                if missing:
                    values["statistic_coverage"] = {
                        attribute: {
                            "valid_window_count": len(valid),
                            "missing_window_ids": missing,
                            "reason": "missing benchmark prices",
                        }
                        for attribute in _SUMMARY_PRICE_METRICS
                        if attribute not in ("window_count_evaluated", "window_count_expected")
                    }
                yield names, values
            else:
                for run, metrics in per_window:
                    name = run.backtest_window.name or run.backtest_date_range_name
                    if not name:
                        name = f"{run.backtest_start_date:%Y-%m-%d} to {run.backtest_end_date:%Y-%m-%d}"
                    yield [label, study, engine, name, None], (
                        {attribute: getattr(metrics, attribute) for attribute in _PRICE_METRICS}
                        if metrics is not None else {}
                    )
