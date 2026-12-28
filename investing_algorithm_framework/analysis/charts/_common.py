"""Shared line rendering and recorded-return preparation."""

from collections import Counter
from collections.abc import Container

import numpy as np
import pandas as pd
from typing import Literal

from finterion_charts import ChartSpec, Indicator, Theme, ThemeName

from .._chart_data import equity_series, history_series


_RETURN_TITLE_SPACE = 32

_EQUITY_COLORS = (
    "#10b981", "#3b82f6", "#f59e0b", "#ef4444",
    "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16",
)


def _strategy_legend_labels(
    labels: dict[str, str], *, reserved: Container[str] = (),
) -> dict[str, str]:
    counts = Counter(labels.values())
    return {
        full: strategy
        if counts[strategy] == 1 and strategy not in labels
        and strategy not in reserved else full
        for full, strategy in labels.items()
    }


ChartTheme = ThemeName | Theme | Literal["light", "dark", "terminal"]


def _validate_chart_height(chart_height: int | None) -> None:
    if chart_height is not None and (
        isinstance(chart_height, bool) or not isinstance(chart_height, int)
        or chart_height <= 0
    ):
        raise ValueError("chart_height must be a positive integer in pixels.")


def _resolve_theme(theme: ChartTheme) -> Theme:
    if theme == "light":
        return Theme.finterion_light
    if theme == "dark":
        return Theme.finterion_dark
    if theme == "terminal":
        return Theme.terminal_dark
    return Theme(theme)


def _line_chart(
    curves: dict[str, pd.Series], title: str, *,
    area_colors: tuple[str, ...] | None = None,
    theme: ChartTheme = "finterion-light",
    panel_id: str = "series",
) -> ChartSpec:
    if not curves:
        raise ValueError(f"{title}: no selected data.")
    aligned = pd.concat(list(curves.values()), axis=1).sort_index()
    if aligned.empty:
        raise ValueError(f"{title}: history is unavailable.")
    finite = aligned.to_numpy()[np.isfinite(aligned.to_numpy())]
    minimum = float(finite.min()) if finite.size else 0.0
    maximum = float(finite.max()) if finite.size else 1.0
    if area_colors:
        minimum, maximum = min(minimum, 0), max(maximum, 0)
    pad = max(maximum - minimum, abs(maximum), abs(minimum), 1) * .02
    bounds = (minimum - pad, maximum + pad)
    if not np.isfinite(bounds).all():
        raise ValueError(f"{title}: range cannot be represented.")
    spec = ChartSpec(
        theme=_resolve_theme(theme), grid="horizontal", initial_zoom={"x": 100},
    )
    anchors = np.ones(len(aligned))
    spec.with_bars(
        time=aligned.index.as_unit("ms").asi8,
        open=anchors, high=anchors, low=anchors, close=anchors,
    )
    if area_colors:
        spec.with_column("area_zero", np.zeros(len(aligned)))
    colors = area_colors or _EQUITY_COLORS
    indicators = []
    for index, label in enumerate(curves):
        column = f"{panel_id}_{index}"
        spec.with_column(column, aligned.iloc[:, index].to_numpy())
        color = colors[index % len(colors)]
        indicators.append(Indicator(
            # A band fills to zero; Finterion's area fills to the panel edge.
            values="area_zero" if area_colors else column,
            lower_values=column if area_colors else None,
            kind="band" if area_colors else "line", label=label, id=column,
            color=color, glow=f"{color}40" if area_colors else None,
        ))
    primary = indicators[0]
    spec.add_panel(Indicator.panel(
        id=panel_id, weight=1, title=title, values=primary.values,
        kind=primary.kind, lower_values=primary.lower_values,
        label=primary.label, color=primary.color, glow=primary.glow,
        overlays=indicators[1:], y_range=bounds,
    ))
    return spec.validate()


def _daily_returns(run):
    from investing_algorithm_framework.services.metrics._returns_helper \
        import daily_twr_returns

    if run.portfolio_snapshots:
        snapshots = list(run.portfolio_snapshots)
        returns = daily_twr_returns(
            snapshots, ffill=False,
        )
        returns.index = pd.to_datetime(returns.index, utc=True)
        observed = pd.Series(
            1, index=pd.to_datetime(
                [snapshot.created_at for snapshot in snapshots], utc=True,
            ),
        ).resample("1D").count().gt(0)
        consecutive = observed & observed.shift(1, fill_value=False)
        returns = returns.where(consecutive.reindex(returns.index))
    else:
        equity = equity_series(run).resample("1D").last()
        returns = equity.pct_change(fill_method=None)
    return returns.replace([np.inf, -np.inf], np.nan)


def _periodic_returns(run, period):
    from investing_algorithm_framework.services.metrics.returns import (
        get_monthly_returns, get_yearly_returns,
    )

    metrics = run.backtest_metrics
    stored = getattr(metrics, f"{period}_returns", ()) \
        if metrics is not None else ()
    if stored:
        return history_series(stored, f"{period} returns")
    if not run.portfolio_snapshots:
        raise ValueError(
            f"{period} returns unavailable: record metrics or snapshots."
        )
    function = get_monthly_returns if period == "monthly" \
        else get_yearly_returns
    return history_series(
        function(list(run.portfolio_snapshots)), f"{period} returns",
    )
