"""Standalone window comparison chart helpers."""

import numpy as np
from finterion_charts import ChartSpec, HBar

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, WindowPart,
)
from .._chart_data import BacktestSource, window_runs
from ._common import (
    ChartTheme, _resolve_theme, _strategy_legend_labels,
    _validate_chart_height,
)


def create_window_comparison_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None, metric="total_net_gain_percentage",
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Compare finite recorded per-window metrics without pooling windows."""
    _validate_chart_height(chart_height)
    labels, values = {}, []
    for name, label, source, run, _ in window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    ):
        value = getattr(run.backtest_metrics, metric, None)
        if value is None or not np.isfinite(value):
            raise ValueError(f"{label}: {metric} is unavailable.")
        labels[label] = f"{source.algorithm_id} / {name} ({run.window_role})"
        values.append(float(value))
    return ChartSpec(
        theme=_resolve_theme(theme), chart_min_height=chart_height,
        title_space=32,
    ).add_panel(HBar(
        id="windows", weight=1, title=title or f"Window comparison: {metric}",
        categories=list(_strategy_legend_labels(labels).values()),
        values=values,
        format="pct2" if metric.endswith("_percentage") else None,
    )).validate()


window_comparison_chart = create_window_comparison_chart
