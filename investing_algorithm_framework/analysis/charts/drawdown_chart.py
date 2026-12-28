"""Standalone drawdown chart helpers."""

from collections.abc import Container

from finterion_charts import ChartCanvas, ChartSpec

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, WindowPart,
)
from .._chart_data import (
    BacktestSource, equity_series, history_series, window_runs,
)
from ._benchmarks import BenchmarkLabels, Benchmarks, _aligned_benchmarks
from ._window_canvas import _window_view
from ._common import (
    ChartTheme, _line_chart, _strategy_legend_labels, _validate_chart_height,
)


def create_drawdown_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None,
    title: str = "Drawdown (fraction of peak)",
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    engine: BacktestEngine | str | None = None,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    theme: ChartTheme = "finterion-light",
    chart_height: int | None = None,
) -> ChartSpec | ChartCanvas:
    """Overlay full-history drawdowns (decimal fractions, not percentages).

    Stored drawdowns are preferred. Otherwise derive from the complete equity
    history, preserving the high-water mark rather than resetting per view.
    Benchmark peaks start at the first available quote on the chart timeline.
    """
    _validate_chart_height(chart_height)
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    return _window_view(
        runs, title, chart_height,
        lambda group: _drawdown_chart(
            group, title, theme, chart_height, benchmarks, benchmark_labels,
        ),
    )


def _drawdown_chart(
    runs, title, theme, chart_height, benchmarks, benchmark_labels,
) -> ChartSpec:
    curves = _drawdown_curves(
        (label, bt, run) for _, label, bt, run, _ in runs
    )
    for label, values in _aligned_benchmarks(
        curves, benchmarks, benchmark_labels,
    ):
        peak = values.cummax()
        curves[label] = (values - peak) / peak
    chart = _line_chart(curves, title, theme=theme)
    chart.display.chart_min_height = chart_height
    return chart.validate()


def _drawdown_curves(
    runs, daterange=None, *, strategy_labels=False,
    reserved: Container[str] = (),
):
    curves = {}
    strategies = {}
    for label, backtest, run in runs:
        if daterange is not None and (
            run.backtest_end_date < daterange.start_date
            or run.backtest_start_date > daterange.end_date
        ):
            continue
        metrics = run.backtest_metrics
        if metrics is not None and metrics.drawdown_series:
            series = history_series(metrics.drawdown_series, label)
        else:
            equity = equity_series(run)
            peak = equity.cummax()
            series = (equity - peak) / peak.where(peak > 0)
        if daterange is not None:
            series = series.loc[daterange.start_date:daterange.end_date]
        curves[label] = series
        if strategy_labels:
            strategies[label] = backtest.algorithm_id or label
    if strategy_labels:
        labels = _strategy_legend_labels(strategies, reserved=reserved)
        return {labels[label]: series for label, series in curves.items()}
    return curves


drawdown_chart = create_drawdown_chart
