"""Standalone drawdown chart helpers."""

from collections.abc import Container

from finterion_charts import ChartSpec

from .._chart_data import equity_series, history_series, require_runs
from ._common import ChartTheme, _line_chart, _strategy_legend_labels


def create_drawdown_chart(
    backtests, *, theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Overlay full-history drawdowns (decimal fractions, not percentages).

    Stored drawdowns are preferred. Otherwise derive from the complete equity
    history, preserving the high-water mark rather than resetting per view.
    """
    return _line_chart(
        _drawdown_curves(backtests), "Drawdown (fraction of peak)",
        theme=theme,
    )


def _drawdown_curves(
    backtests, daterange=None, *, strategy_labels=False,
    reserved: Container[str] = (),
):
    curves = {}
    strategies = {}
    for label, backtest, _, _, run in require_runs(backtests):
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
