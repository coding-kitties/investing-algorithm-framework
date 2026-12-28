"""Standalone window chart helpers."""

import pandas as pd
from finterion_charts import ChartSpec

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, WindowPart,
)
from .._chart_data import BacktestSource, window_runs
from ._common import ChartTheme, _resolve_theme, _validate_chart_height


def create_window_chart(
    backtests: BacktestSource | None = None,
    reference: pd.DataFrame | None = None, *,
    backtest: Backtest | None = None,
    title: str = "Selected train/test windows",
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Reuse the window timeline renderer with selected BacktestIndex runs."""
    from ..backtest_window_analysis import plot_backtest_windows

    if reference is None:
        raise ValueError("A reference price DataFrame is required.")
    _validate_chart_height(chart_height)
    windows = []
    for _, _, _, run, _ in window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    ):
        if run.backtest_window not in windows:
            windows.append(run.backtest_window)
    chart = plot_backtest_windows(
        reference, windows, theme=_resolve_theme(theme), title=title,
        initial_zoom={"x": 100},
    )
    chart.display.chart_min_height = chart_height
    chart.display.title_space = 32
    return chart.validate()


window_chart = create_window_chart
create_backtest_window_chart = create_window_chart
