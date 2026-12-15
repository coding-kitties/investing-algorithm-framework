"""Standalone window comparison chart helpers."""

import numpy as np
from finterion_charts import ChartSpec, HBar

from .._chart_data import require_runs
from ._common import ChartTheme, _resolve_theme


def create_window_comparison_chart(
    backtests, *, metric="total_net_gain_percentage",
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Compare finite recorded per-window metrics without pooling windows."""
    labels, values = [], []
    for label, _, _, _, run in require_runs(backtests):
        value = getattr(run.backtest_metrics, metric, None)
        if value is None or not np.isfinite(value):
            raise ValueError(f"{label}: {metric} is unavailable.")
        labels.append(f"{label} ({run.window_role})")
        values.append(float(value))
    return ChartSpec(theme=_resolve_theme(theme)).add_panel(HBar(
        id="windows", weight=1, title=f"Window comparison: {metric}",
        categories=labels, values=values,
        format="pct2" if metric.endswith("_percentage") else None,
    )).validate()


window_comparison_chart = create_window_comparison_chart
