"""Cumulative portfolio returns over time."""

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
    ChartTheme, _RETURN_TITLE_SPACE, _line_chart, _strategy_legend_labels,
    _validate_chart_height,
)


def create_total_returns_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str = "Cumulative return",
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None, theme: ChartTheme = "finterion-light",
    strategy_labels: bool = True,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec | ChartCanvas:
    """Plot each run's cumulative return as a fraction (0.10 means +10%).

    Prefer recorded values. Otherwise use equity relative to its initial
    value, without adjusting for deposits or withdrawals.
    """
    _validate_chart_height(chart_height)
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    return _window_view(
        runs, title, chart_height,
        lambda group: _total_chart(
            group, title, theme, chart_height, strategy_labels,
            benchmarks, benchmark_labels,
        ),
    )


def _total_chart(
    runs, title, theme, chart_height, strategy_labels, benchmarks,
    benchmark_labels,
) -> ChartSpec:
    curves = {}
    strategies = {}
    for _, label, source, run, _ in runs:
        strategies[label] = source.algorithm_id or label
        metrics = run.backtest_metrics
        if metrics is not None and metrics.cumulative_return_series:
            curves[label] = history_series(
                metrics.cumulative_return_series, label, finite=True,
            )
        else:
            equity = equity_series(run)
            if equity.iloc[0] == 0:
                raise ValueError(f"{label}: initial equity cannot be zero.")
            curves[label] = equity / equity.iloc[0] - 1
    for label, prices in _aligned_benchmarks(
        curves, benchmarks, benchmark_labels,
    ):
        curves[label] = prices / prices.dropna().iloc[0] - 1
    if strategy_labels:
        labels = _strategy_legend_labels(
            strategies, reserved=curves.keys() - strategies.keys(),
        )
        curves = {
            labels.get(key, key): values for key, values in curves.items()
        }
    chart = _line_chart(curves, title, theme=theme)
    chart.display.title_space = _RETURN_TITLE_SPACE
    chart.display.chart_min_height = chart_height
    return chart.validate()
