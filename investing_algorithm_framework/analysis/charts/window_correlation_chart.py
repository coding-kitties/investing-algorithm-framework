"""Standalone window correlation chart helpers."""

import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec

from investing_algorithm_framework.domain import (
    Backtest, BacktestDateRange, BacktestEngine, WindowPart,
)
from .._chart_data import BacktestSource, window_runs
from ._common import ChartTheme, _resolve_theme, _validate_chart_height
from ._window_canvas import _window_view


def create_window_correlation_chart(
    backtests: BacktestSource | None = None,
    assets_data: dict[str, pd.DataFrame] | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec | ChartCanvas:
    """Plot asset-return correlations once per selected window."""
    from ..backtest_window_analysis import plot_window_correlation_matrix

    if not assets_data:
        raise ValueError("Supply asset price DataFrames in assets_data.")
    _validate_chart_height(chart_height)
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )

    def render(group):
        spans = {
            (run.backtest_start_date, run.backtest_end_date)
            for _, _, _, run, _ in group
        }
        if len(spans) != 1:
            raise ValueError(
                "Window correlation requires one date range per window. "
                "Select a window_part or narrow the selection."
            )
        start, end = spans.pop()
        chart = plot_window_correlation_matrix(
            assets_data, date_range=BacktestDateRange(start, end),
            title=title or f"{group[0][0]}: asset return correlation",
            theme=_resolve_theme(theme),
        )
        chart.display.chart_min_height = chart_height
        chart.display.title_space = 32
        return chart.validate()

    return _window_view(
        runs, title or "Asset return correlation", chart_height, render,
    )


window_correlation_chart = create_window_correlation_chart
