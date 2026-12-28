"""Rolling risk charts from recorded .obtf histories."""

from finterion_charts import ChartCanvas, ChartSpec

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, WindowPart,
)
from .._chart_data import BacktestSource, history_series, window_runs
from ._common import (
    ChartTheme, _line_chart, _strategy_legend_labels, _validate_chart_height,
)
from ._window_canvas import _window_view


_HISTORIES = {
    "sharpe": "rolling_sharpe_ratio",
    "sortino": "rolling_sortino_ratio",
    "volatility": "rolling_volatility",
}


def create_rolling_sharpe_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    theme: ChartTheme = "finterion-light", chart_height: int | None = None,
    height: int = 720,
) -> ChartSpec | ChartCanvas:
    """Plot recorded rolling Sharpe ratios, raising if history is missing."""
    return create_rolling_risk_chart(
        backtests, backtest=backtest, title=title, engine=engine,
        window_name=window_name, window_part=window_part, metric="sharpe",
        theme=theme, chart_height=chart_height, height=height,
    )


def create_rolling_sortino_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    theme: ChartTheme = "finterion-light", chart_height: int | None = None,
    height: int = 720,
) -> ChartSpec | ChartCanvas:
    """Plot recorded rolling Sortino ratios, raising if history is missing."""
    return create_rolling_risk_chart(
        backtests, backtest=backtest, title=title, engine=engine,
        window_name=window_name, window_part=window_part, metric="sortino",
        theme=theme, chart_height=chart_height, height=height,
    )


def create_rolling_volatility_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    theme: ChartTheme = "finterion-light", chart_height: int | None = None,
    height: int = 720,
) -> ChartSpec | ChartCanvas:
    """Plot recorded annualized rolling volatility, requiring its history."""
    return create_rolling_risk_chart(
        backtests, backtest=backtest, title=title, engine=engine,
        window_name=window_name, window_part=window_part, metric="volatility",
        theme=theme, chart_height=chart_height, height=height,
    )


def create_rolling_risk_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None, height: int = 720,
    metric: str = "sharpe", theme: ChartTheme = "finterion-light",
) -> ChartSpec | ChartCanvas:
    """Plot recorded Sharpe, Sortino or volatility histories.

    Use ``metric="all"`` for three panels. Every selected run must contain
    the requested .obtf histories on the same timeline.
    ``height`` sizes the multi-window notebook canvas in pixels, while
    ``chart_height`` sets the minimum height of each chart.
    """
    _validate_chart_height(chart_height)
    if metric not in (*_HISTORIES, "all"):
        raise ValueError("metric must be sharpe, sortino, volatility or all.")
    metrics = tuple(_HISTORIES) if metric == "all" else (metric,)
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    return _window_view(
        runs, title or ("Rolling risk" if metric == "all"
                        else f"Rolling {metric.title()}"), chart_height,
        lambda group: _risk_panels(group, metrics, title, theme, chart_height),
        height=height,
    )


def _risk_panels(runs, metrics, title, theme, chart_height):
    labels = _strategy_legend_labels({
        label: source.algorithm_id or label for _, label, source, _, _ in runs
    })
    curves = {metric: {} for metric in metrics}
    for window, label, _, run, _ in runs:
        histories = {
            metric: getattr(run.backtest_metrics, _HISTORIES[metric], None)
            for metric in metrics
        }
        missing = [_HISTORIES[m] for m, history in histories.items()
                   if not history]
        if missing:
            raise ValueError(
                f"{label} ({window}): missing {', '.join(missing)}. "
                "Regenerate the .obtf bundle with these metrics enabled."
            )
        timeline = None
        for metric, history in histories.items():
            series = history_series(history, f"{label}: {_HISTORIES[metric]}")
            if timeline is not None and not series.index.equals(timeline):
                raise ValueError(
                    f"{label}: inconsistent rolling history timestamps "
                    f"for {_HISTORIES[metric]}."
                )
            timeline = series.index
            curves[metric][labels[label]] = series

    charts = []
    for metric in metrics:
        heading = f"Rolling {metric.title()}"
        if title:
            heading = (
                title if len(metrics) == 1 else f"{title}: {metric.title()}"
            )
        charts.append(_line_chart(
            curves[metric], heading, theme=theme,
            panel_id=metric if len(metrics) > 1 else "series",
        ))
    chart = charts[0]
    for extra in charts[1:]:
        chart.with_columns(extra.columns).add_panels(extra.panels)
    chart.display.chart_min_height = chart_height
    chart.display.title_space = 32
    return chart.validate()


rolling_risk_chart = create_rolling_risk_chart
