"""Equity and full-history drawdown on a shared time axis."""

from typing import Iterable

import numpy as np
import pandas as pd
from finterion_charts import ChartSpec
from finterion_charts.builder import IndicatorPanel

from investing_algorithm_framework.domain import Backtest, BacktestDateRange
from investing_algorithm_framework.domain.backtesting.backtest_utils import \
    BacktestIndex
from ._benchmarks import BenchmarkLabels, Benchmarks
from ._common import ChartTheme, _line_chart
from .drawdown_chart import _drawdown_curves
from .equity_chart import equity_chart


def equity_drawdown_chart(
    backtests: Backtest | BacktestIndex | Iterable[Backtest],
    daterange: BacktestDateRange,
    *,
    normalize: bool = True,
    benchmark: pd.Series | None = None,
    benchmark_label: str = "Benchmark",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    strategy_labels: bool = False,
    height: int | None = None,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Show equity above drawdown for runs overlapping ``daterange``.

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
        backtests, daterange, strategy_labels=strategy_labels,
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
    equity.display.chart_min_height = height
    drawdown.panels[0].id = "drawdown"
    return equity.add_panels(drawdown.panels).validate()


create_equity_drawdown_chart = equity_drawdown_chart
