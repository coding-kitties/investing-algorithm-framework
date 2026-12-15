"""Monthly return heatmaps for named backtest windows."""

from finterion_charts import ChartCanvas

from ._benchmarks import BenchmarkLabels, Benchmarks
from ._common import ChartTheme
from ._window_canvas import WindowCharts, WindowLayout
from ._window_returns import _window_returns_heatmap


def monthly_return_heatmap(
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
    """Show monthly returns for each named ``(backtests, daterange)`` pair.

    Only runs contained in the supplied date range are included. Each year
    has Jan–Dec columns and a compounded Year total. For a partial year, the
    total is labeled ``(partial)`` and uses only the window's months, without
    annualizing. The total stays blank if any covered month is missing for
    that run. Use ``strategy_labels=True`` to shorten unambiguous run labels.
    ``benchmarks=[{"btc": close_prices}]`` adds price-return rows per window;
    ``benchmark_labels`` can rename them by ID.

    The default dropdown shows one window at a time. ``layout="stack"`` shows
    all windows in one column and accepts a per-chart ``chart_height`` in
    pixels (default 720). ``height`` sets only the notebook canvas height.
    """
    return _window_returns_heatmap(
        windows, period="monthly", strategy_labels=strategy_labels,
        theme=theme, layout=layout, chart_height=chart_height, height=height,
        benchmarks=benchmarks, benchmark_labels=benchmark_labels,
    )


monthly_returns_heatmap = monthly_return_heatmap
