"""Equity and full-history drawdown on a shared time axis."""

import numpy as np
import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec
from finterion_charts.builder import IndicatorPanel

from investing_algorithm_framework.domain import (
    Backtest, BacktestDateRange, BacktestEngine, WindowPart,
)
from investing_algorithm_framework.domain.backtesting.backtest_utils import \
    BacktestIndex
from .._chart_data import BacktestSource, require_runs
from ._benchmarks import BenchmarkLabels, Benchmarks, _resolve_benchmarks
from ._window_canvas import WindowLayout
from ._common import ChartTheme, _line_chart
from .drawdown_chart import _drawdown_curves
from .equity_chart import _equity_views, equity_chart


def equity_drawdown_chart(
    backtests: BacktestSource | None = None,
    daterange: BacktestDateRange | None = None,
    *,
    backtest: Backtest | None = None,
    title: str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    engine: BacktestEngine | str | None = None,
    chart_height: int | None = None,
    layout: WindowLayout = "single",
    normalize: bool = True,
    benchmark: pd.Series | None = None,
    benchmark_label: str = "Benchmark",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    strategy_labels: bool | None = None,
    height: int | None = None,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec | ChartCanvas:
    """Show equity above drawdown per window or across a fixed daterange.

    Without a daterange, overlay strategies in each matching window and
    use a canvas only for multiple windows. ``chart_height`` sizes each
    chart and ``height`` sizes the notebook canvas.

    Equity options match ``equity_chart``. Drawdown uses recorded values or
    the full-history high-water mark before clipping to the selected range,
    and is shaded in red between each drawdown series and zero.
    Both panels share timestamps; missing observations remain gaps without
    interpolation. Benchmark drawdowns use the running peak of each
    displayed benchmark curve, starting independently in each window.
    With ``strategy_labels=True``, strategies with one plotted run are labeled
    by ID alone; multiple runs of the same strategy keep their full labels.
    ``height`` sets the chart's minimum height in pixels. When displaying
    directly in Jupyter, pass the same height to ``display_in_jupyter`` to
    enlarge its iframe as well.
    Index bundles are streamed separately for each panel; one-shot backtest
    iterables are retained so both panels can read the same selection.
    """
    if strategy_labels is None:
        strategy_labels = daterange is None
    if daterange is None:
        return _equity_views(
            backtests, backtest, title=title, window_name=window_name,
            window_part=window_part, engine=engine, theme=theme,
            references=_resolve_benchmarks(
                benchmarks, benchmark_labels, benchmark=benchmark,
                benchmark_label=benchmark_label,
            ),
            chart_height=chart_height,
            height=720 if height is None else height,
            layout=layout, add_drawdown=_add_drawdown, normalize=normalize,
            strategy_labels=strategy_labels,
        )
    if any(value is not None for value in (
        backtest, window_name, window_part, engine, chart_height,
    )) or layout != "single":
        raise ValueError("Use window options without an explicit daterange.")
    if backtests is None:
        raise ValueError("No backtest selected.")
    if height is not None and (
        isinstance(height, bool) or not isinstance(height, int) or height <= 0
    ):
        raise ValueError("height must be a positive integer in pixels.")
    if not isinstance(backtests, (Backtest, BacktestIndex)):
        backtests = tuple(backtests)
    equity = equity_chart(
        backtests, daterange, normalize=normalize, benchmark=benchmark,
        benchmark_label=benchmark_label,
        benchmarks=benchmarks, benchmark_labels=benchmark_labels,
        strategy_labels=strategy_labels, theme=theme,
    )
    if title:
        equity.panels[0].title = title
    equity.display.chart_min_height = height
    runs = (
        (label, bt, run) for label, bt, _, _, run in require_runs(backtests)
    )
    return _add_drawdown(equity, runs, daterange, strategy_labels, theme)


def _add_drawdown(equity, runs, daterange, strategy_labels, theme):
    assert equity.bars is not None
    equity_panel = equity.panels[0]
    assert isinstance(equity_panel, IndicatorPanel)
    benchmark_drawdowns = {}
    timestamps = pd.to_datetime(equity.bars["time"], unit="ms", utc=True)
    for overlay in equity_panel.overlays or ():
        column = overlay.id
        if column is None or not (
            column == "benchmark" or column.startswith("benchmark_")
        ):
            continue
        assert overlay.label is not None
        values = pd.Series(equity.columns[column], index=timestamps)
        peak = values.cummax()
        benchmark_drawdowns[overlay.label] = (values - peak) / peak
    curves = _drawdown_curves(
        runs, daterange, strategy_labels=strategy_labels,
        reserved=benchmark_drawdowns,
    )
    curves.update(benchmark_drawdowns)
    drawdown = _line_chart(
        curves,
        "Drawdown (fraction of peak)",
        area_colors=("#b91c1c", "#e11d48", "#ef4444", "#9f1239"),
        theme=theme,
    )
    assert equity.bars is not None and drawdown.bars is not None
    times = np.union1d(equity.bars["time"], drawdown.bars["time"])
    for chart in (equity, drawdown):
        assert chart.bars is not None
        for column, values in chart.columns.items():
            equity.with_column(
                column,
                pd.Series(values, index=chart.bars["time"]).reindex(times),
            )
    anchors = np.ones(len(times))
    equity.with_bars(
        time=times, open=anchors, high=anchors, low=anchors, close=anchors,
    )
    equity.panels[0].weight = 2
    drawdown.panels[0].id = "drawdown"
    return equity.add_panels(drawdown.panels).validate()


create_equity_drawdown_chart = equity_drawdown_chart
