"""Standalone window chart helpers."""

import pandas as pd
from finterion_charts import ChartSpec

from .._chart_data import require_runs
from ._common import ChartTheme, _resolve_theme


def create_window_chart(
    backtests, reference: pd.DataFrame, *,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Reuse the window timeline renderer with selected BacktestIndex runs."""
    from ..backtest_window_analysis import plot_backtest_windows

    return plot_backtest_windows(
        reference, [
            item[-1].backtest_window
            for item in require_runs(backtests)
        ],
        theme=_resolve_theme(theme), title="Selected train/test windows",
        initial_zoom={"x": 100},
    )


window_chart = create_window_chart
