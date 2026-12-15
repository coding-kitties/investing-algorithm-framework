"""Standalone returns chart helpers."""

from datetime import datetime
from typing import Literal

import pandas as pd
from finterion_charts import ChartSpec, Heatmap, VBar

from investing_algorithm_framework.domain import BacktestDateRange

from .._chart_data import BacktestSource, require_runs
from ._benchmarks import (
    BenchmarkLabels, Benchmarks, _append_benchmark_rows, _resolve_benchmarks,
    _return_benchmark_quotes,
)
from ._common import (
    ChartTheme, _periodic_returns, _resolve_theme, _strategy_legend_labels,
)


def _return_matrix(
    backtests: BacktestSource, period: Literal["monthly", "yearly"],
    strategy_labels: bool, daterange: BacktestDateRange | None = None,
    *, benchmark_quotes: dict[str, pd.Series] | None = None,
) -> tuple[pd.DataFrame, list[tuple[datetime, datetime]]]:
    frequency = "M" if period == "monthly" else "Y"
    rows = []
    strategies = {}
    spans = []
    for label, backtest, _, _, run in require_runs(backtests):
        if daterange is not None and not (
            daterange.start_date <= run.backtest_start_date
            and run.backtest_end_date <= daterange.end_date
        ):
            continue
        series = _periodic_returns(run, period).dropna()
        if series.empty:
            raise ValueError(f"{label}: no finite {period} returns.")
        periods = series.index.tz_localize(None).to_period(frequency)
        if periods.has_duplicates:
            unit = "month" if period == "monthly" else "year"
            raise ValueError(f"{label}: multiple returns in the same {unit}.")
        rows.append(pd.Series(series.to_numpy(), index=periods, name=label))
        spans.append((run.backtest_start_date, run.backtest_end_date))
        if strategy_labels:
            strategies[label] = backtest.algorithm_id or label
    if not rows:
        raise ValueError("No complete backtest runs within the window date range.")
    matrix = pd.concat(rows, axis=1).T
    if strategy_labels:
        matrix = matrix.rename(index=_strategy_legend_labels(
            strategies, reserved=benchmark_quotes or (),
        ))
    if benchmark_quotes:
        ranges = (
            [(daterange.start_date, daterange.end_date)] if daterange
            else list(dict.fromkeys(spans))
        )
        matrix = _append_benchmark_rows(matrix, benchmark_quotes, ranges, period)
        spans.extend(span for _ in benchmark_quotes for span in ranges)
    return matrix, spans


def create_returns_chart(
    backtests, *, period="monthly", kind="bar",
    strategy_labels=False, theme: ChartTheme = "finterion-light",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec:
    """Plot recorded periodic returns as bars or a comparison heatmap.

    Bars omit unavailable periods; heatmap cells for missing periods stay null.
    Yearly values are recorded per run and may cover only part of a year.
    In a heatmap, ``strategy_labels=True`` shortens unambiguous row labels.
    Values are stored fractions and displayed as percentages.
    In heatmap mode, supply benchmarks as ``[{"btc": close_prices}]`` and
    optional labels keyed by the same IDs. A benchmark gets one row per
    distinct run date range so unrelated partial periods aren't combined.
    """
    if period not in ("monthly", "yearly"):
        raise ValueError("period must be monthly or yearly.")
    if kind not in ("bar", "heatmap"):
        raise ValueError("kind must be bar or heatmap.")
    if kind == "bar" and (benchmarks is not None or benchmark_labels is not None):
        raise ValueError('Benchmarks require kind="heatmap".')
    spec = ChartSpec(theme=_resolve_theme(theme))
    if kind == "heatmap":
        quotes = _return_benchmark_quotes(_resolve_benchmarks(benchmarks, benchmark_labels))
        matrix, _ = _return_matrix(
            backtests, period, strategy_labels, benchmark_quotes=quotes,
        )
        periods = pd.period_range(
            matrix.columns.min(), matrix.columns.max(),
            freq="M" if period == "monthly" else "Y",
        )
        return spec.add_panel(Heatmap(
            id=f"{period}_returns", weight=1,
            title=f"{period.title()} returns by run",
            rows=matrix.index.tolist(), cols=periods.astype(str).tolist(),
            values=matrix.reindex(columns=periods).to_numpy().tolist(),
            format="pct2",
        )).validate()
    for index, (label, _, _, _, run) in enumerate(
        require_runs(backtests),
    ):
        series = _periodic_returns(run, period).dropna()
        if series.empty:
            raise ValueError(f"{label}: no finite {period} returns.")
        spec.add_panel(VBar(
            id=f"returns_{index}", weight=1,
            title=f"{label}: {period} returns",
            categories=series.index.strftime(
                "%Y-%m" if period == "monthly" else "%Y",
            ).tolist(),
            values=series.to_list(), format="pct2",
        ))
    return spec.validate()


returns_chart = create_returns_chart
