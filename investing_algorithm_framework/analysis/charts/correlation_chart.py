"""Standalone correlation chart helpers."""

import pandas as pd
from finterion_charts import ChartSpec, Heatmap

from .._chart_data import require_runs
from ._common import ChartTheme, _daily_returns, _resolve_theme


def create_correlation_chart(
    backtests, *, min_periods=3, theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Pairwise daily return correlations on common timestamps, never levels.

    Each curve identifies its strategy/study/engine/window. Missing and
    constant series yield null cells; no forward-fill or zero imputation.
    """
    if isinstance(min_periods, bool) or not isinstance(min_periods, int) \
            or min_periods < 2:
        raise ValueError("min_periods must be an integer of at least two.")
    curves = {
        label: _daily_returns(run)
        for label, _, _, _, run in require_runs(backtests)
    }
    frame = pd.concat(curves, axis=1).sort_index()
    correlation = frame.corr(min_periods=min_periods)
    return ChartSpec(theme=_resolve_theme(theme)).add_panel(Heatmap(
        id="correlation", weight=1,
        title=f"Daily return correlation (at least {min_periods} shared days)",
        rows=list(curves), cols=list(curves),
        values=correlation.to_numpy().tolist(), range=1,
    )).validate()


correlation_chart = create_correlation_chart
