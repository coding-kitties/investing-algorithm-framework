"""Yearly return heatmaps for named backtest windows."""

from finterion_charts import ChartCanvas

from ._benchmarks import BenchmarkLabels, Benchmarks
from ._common import ChartTheme
from ._window_canvas import WindowCharts, WindowLayout
from ._window_returns import _window_returns_heatmap


def yearly_return_heatmap(
    windows: WindowCharts,
    *,
    strategy_labels: bool = False,
    theme: ChartTheme = "finterion-light",
    layout: WindowLayout = "single",
    chart_height: int | None = None,
    height: int = 720,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartCanvas:
    """Show recorded yearly returns for each named ``(backtests, daterange)``.

    Only runs contained in the supplied date range are included. Partial
    calendar years are labeled on the individual return cells when supported
    by the renderer, or in the year header with Finterion Charts 1.8.
    Independent runs are never joined or annualized. Use
    ``strategy_labels=True`` to shorten unambiguous run labels.
    ``benchmarks=[{"btc": close_prices}]`` adds price-return rows per window;
    ``benchmark_labels`` can rename them by ID.

    The default dropdown shows one window at a time. ``layout="stack"`` shows
    all windows in one column and accepts a per-chart ``chart_height`` in
    pixels (default 720). ``height`` sets only the notebook canvas height.
    """
    return _window_returns_heatmap(
        windows, period="yearly", strategy_labels=strategy_labels,
        theme=theme, layout=layout, chart_height=chart_height, height=height,
        benchmarks=benchmarks, benchmark_labels=benchmark_labels,
    )


yearly_returns_heatmap = yearly_return_heatmap
