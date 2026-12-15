"""Standalone return distribution chart helpers."""

from typing import Callable, Literal

from finterion_charts import ChartCanvas, ChartSpec, Histogram

from investing_algorithm_framework.domain import BacktestRun

from .._chart_data import require_runs
from ._common import ChartTheme, _daily_returns, _resolve_theme


def create_return_distribution_chart(
    backtests, *, bins=30, layout: Literal["stack", "grid"] = "stack",
    theme: ChartTheme | None = None,
    run_label: Callable[[str, BacktestRun], str] | None = None,
    chart_height: int | None = None,
) -> ChartSpec | ChartCanvas:
    """Plot daily return histograms, excluding unavailable observations.

    The default stacks panels in one chart. The grid keeps each run separate
    and lets readers select runs with checkboxes.
    ``run_label`` receives the strategy ID and run. Return a unique, nonempty
    label for each run; grid labels appear in the selector and chart titles.
    ``chart_height`` sets each grid chart's height (320 px by default), or
    the minimum height of the single chart in stacked layout.
    """
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("bins must be a positive integer.")
    if layout not in ("stack", "grid"):
        raise ValueError("layout must be stack or grid.")
    if chart_height is not None and (
        isinstance(chart_height, bool) or not isinstance(chart_height, int)
        or chart_height <= 0
    ):
        raise ValueError("chart_height must be a positive integer in pixels.")
    default_theme = "tradingview-dark" if layout == "grid" else "finterion-light"
    resolved_theme = _resolve_theme(default_theme if theme is None else theme)
    spec = ChartSpec(theme=resolved_theme)
    if layout == "stack":
        spec.display.chart_min_height = chart_height
    charts: dict[str, ChartSpec] = {}
    labels: set[str] = set()
    for index, (label, backtest, _, _, run) in enumerate(
        require_runs(backtests),
    ):
        returns = _daily_returns(run).dropna()
        if returns.empty:
            raise ValueError(f"{label}: no finite daily returns.")
        if run_label is not None:
            label = run_label(backtest.algorithm_id, run)
            if not isinstance(label, str) or not label.strip():
                raise ValueError("run_label must return a nonempty string.")
            if label in labels:
                raise ValueError(f"Duplicate histogram run label: {label!r}.")
            labels.add(label)
        if layout == "grid":
            charts[label] = ChartSpec(theme=resolved_theme).add_panel(
                Histogram(
                    id="daily-returns", weight=1, title=label,
                    values=returns.tolist(), bins=bins, color="#16877a",
                    show_mean=True, format_x="pct1",
                    x_label="Daily return", y_label="Number of days",
                )
            )
            continue
        spec.add_panel(Histogram(
            id=f"distribution_{index}", weight=1,
            title=f"{label}: daily returns", values=returns.tolist(),
            bins=bins, format_x="pct2",
        ))
    if layout == "grid":
        return ChartCanvas(
            "Daily return distributions", charts, layout="grid", columns=3,
            chart_height=320 if chart_height is None else chart_height,
            selector={"type": "checkboxes", "label": "Runs"},
            selected=list(charts),
        )
    return spec.validate()


return_distribution_chart = create_return_distribution_chart
