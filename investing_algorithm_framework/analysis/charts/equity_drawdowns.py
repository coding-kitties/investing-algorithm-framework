"""Selectable equity and drawdown charts for multiple backtest windows."""

import pandas as pd
from finterion_charts import ChartCanvas

from ._benchmarks import BenchmarkLabels, Benchmarks
from ._common import ChartTheme
from ._window_canvas import (
    WindowCharts, WindowLayout, _WindowChartCanvas, _validate_window_canvas,
)
from .equity_drawdown_chart import equity_drawdown_chart


def equity_drawdowns(
    windows: WindowCharts,
    *,
    normalize: bool = True,
    benchmark: pd.Series | None = None,
    benchmark_label: str = "Benchmark",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    strategy_labels: bool = False,
    height: int = 720,
    chart_height: int | None = None,
    theme: ChartTheme = "finterion-light",
    layout: WindowLayout = "single",
) -> ChartCanvas:
    """Show equity/drawdown charts for multiple named windows.

    Map each selector label to its backtest source and date range. Pass a
    filtered index for each window to keep independent runs separate. The
    benchmark is normalized independently by each chart.
    Use ``layout="stack"`` to show all windows in one column, with checkboxes
    instead of a dropdown. The default shows one window at a time.
    ``height`` sets the notebook canvas height in pixels. In stacked layout,
    ``chart_height`` sets the height of each window chart (720 px by default).
    In single layout the selected chart fills the available canvas space.
    Standalone HTML fills the browser viewport.
    """
    _validate_window_canvas(layout, height, chart_height)
    charts = {
        name: equity_drawdown_chart(
            backtests, daterange, normalize=normalize, benchmark=benchmark,
            benchmark_label=benchmark_label, strategy_labels=strategy_labels,
            benchmarks=benchmarks, benchmark_labels=benchmark_labels,
            theme=theme,
        )
        for name, (backtests, daterange) in windows.items()
    }
    return _WindowChartCanvas(
        "Equity and drawdown by window", charts, height=height,
        chart_height=720 if chart_height is None else chart_height,
        layout=layout,
    )
