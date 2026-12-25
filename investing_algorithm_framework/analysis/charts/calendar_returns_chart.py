"""Standalone calendar returns chart helpers."""

import pandas as pd
from finterion_charts import ChartSpec, Heatmap

from .._chart_data import individual_run
from ._benchmarks import (
    BenchmarkLabels, Benchmarks, _benchmark_period_returns, _resolve_benchmarks,
    _return_benchmark_quotes,
)
from ._common import ChartTheme, _periodic_returns, _resolve_theme


def create_calendar_returns_chart(
    backtests, *, theme: ChartTheme = "finterion-light",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec:
    """Calendar heatmap for one selected run; missing months stay null.

    Optional ``benchmarks=[{"btc": close_prices}]`` adds a separate calendar
    panel per price series, aligned to the selected run's date range.
    ``benchmark_labels`` optionally renames panels by benchmark ID.
    """
    label, _, _, _, run = individual_run(backtests)
    series = _periodic_returns(run, "monthly")
    if series.empty:
        raise ValueError("Monthly return history is unavailable.")
    frame = pd.DataFrame({
        "year": series.index.year, "month": series.index.month,
        "value": series.to_numpy(),
    })
    if frame.duplicated(["year", "month"]).any():
        raise ValueError("Conflicting monthly returns for the same month.")
    references = _return_benchmark_quotes(_resolve_benchmarks(benchmarks, benchmark_labels))
    first_year, last_year = int(frame.year.min()), int(frame.year.max())
    if references:
        first_year = min(first_year, run.backtest_start_date.year)
        last_year = max(last_year, run.backtest_end_date.year)
    years = range(first_year, last_year + 1)
    months = range(1, 13)
    cols = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    matrix = frame.pivot(index="year", columns="month", values="value").reindex(
        index=years, columns=months,
    )
    spec = ChartSpec(theme=_resolve_theme(theme)).add_panel(Heatmap(
        id="calendar", weight=1, title=f"{label}: monthly returns",
        rows=[str(year) for year in years], cols=cols,
        values=matrix.to_numpy().tolist(), format="pct2",
    ))
    periods = pd.period_range(f"{first_year}-01", f"{last_year}-12", freq="M")
    for index, (name, prices) in enumerate(references.items()):
        returns = _benchmark_period_returns(
            prices, run.backtest_start_date, run.backtest_end_date, "monthly",
        )
        spec.add_panel(Heatmap(
            id=f"benchmark_{index}", weight=1, title=f"{name}: monthly returns",
            rows=[str(year) for year in years], cols=cols, format="pct2",
            values=returns.reindex(periods).to_numpy().reshape(len(years), 12).tolist(),
        ))
    return spec.validate()


calendar_returns_chart = create_calendar_returns_chart
