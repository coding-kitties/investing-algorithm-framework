"""Standalone window correlation chart helpers."""

import pandas as pd
from finterion_charts import ChartSpec

from investing_algorithm_framework.domain import BacktestDateRange
from .._chart_data import individual_run
from ._common import ChartTheme, _resolve_theme


def create_window_correlation_chart(
    backtests, assets_data: dict[str, pd.DataFrame], *,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Reuse the asset-return correlation view for one selected run's range."""
    from ..backtest_window_analysis import plot_window_correlation_matrix

    label, _, _, _, run = individual_run(backtests)
    return plot_window_correlation_matrix(
        assets_data, date_range=BacktestDateRange(
            run.backtest_start_date, run.backtest_end_date,
        ), title=f"{label}: asset return correlation", theme=_resolve_theme(theme),
    )


window_correlation_chart = create_window_correlation_chart
