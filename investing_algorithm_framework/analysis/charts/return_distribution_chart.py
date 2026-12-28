"""Standalone return distribution chart helpers."""

from typing import Callable, Literal

import numpy as np
import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec, Histogram

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, BacktestRun, WindowPart,
)

from .._chart_data import BacktestSource, window_runs
from ._benchmarks import (
    BenchmarkLabels, Benchmarks, _resolve_benchmarks, _return_benchmark_quotes,
)
from ._common import (
    ChartTheme, _daily_returns, _resolve_theme, _strategy_legend_labels,
    _RETURN_TITLE_SPACE, _validate_chart_height,
)
from ._window_canvas import _window_view


def create_return_distribution_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    bins=30, layout: Literal["stack", "grid"] = "stack",
    theme: ChartTheme | None = None,
    run_label: Callable[[str, BacktestRun], str] | None = None,
    chart_height: int | None = None,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec | ChartCanvas:
    """Plot daily return histograms, excluding unavailable observations.

    The default stacks panels per window with a dropdown for multiple
    windows. The explicit grid keeps each run separate
    and lets readers select runs with checkboxes.
    Panels show "Return distribution: <strategy ID>" unless a longer label
    is needed to distinguish runs. Grid selectors use the labels alone.
    ``run_label`` receives the strategy ID and run. Return a unique, nonempty
    label for each run; grid labels appear in the selector and chart titles.
    ``chart_height`` sets each grid chart's height (320 px by default), or
    the minimum height of the single chart in stacked layout.
    Benchmarks use consecutive UTC daily closes within each distinct run
    date range. Missing days are not filled or bridged.
    """
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("bins must be a positive integer.")
    if layout not in ("stack", "grid"):
        raise ValueError("layout must be stack or grid.")
    _validate_chart_height(chart_height)
    quotes = _return_benchmark_quotes(
        _resolve_benchmarks(benchmarks, benchmark_labels)
    )
    default_theme = (
        "tradingview-dark" if layout == "grid" else "finterion-light"
    )
    resolved_theme = _resolve_theme(default_theme if theme is None else theme)
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    if layout == "grid":
        return _distribution_chart(
            runs, title, bins, layout, resolved_theme, run_label,
            chart_height, quotes,
        )
    return _window_view(
        runs, title or "Daily return distributions", chart_height,
        lambda group: _distribution_chart(
            group, title, bins, layout, resolved_theme, run_label,
            chart_height, quotes,
        ),
    )


def _distribution_chart(
    runs, title, bins, layout, resolved_theme, run_label, chart_height, quotes,
):
    spec = ChartSpec(theme=resolved_theme, title_space=_RETURN_TITLE_SPACE)
    if layout == "stack":
        spec.display.chart_min_height = chart_height
    charts: dict[str, ChartSpec] = {}
    labels: set[str] = set()

    def add_histogram(
        label: str, returns: pd.Series, *, custom: bool = False,
    ) -> None:
        if returns.empty or not np.isfinite(returns).all():
            raise ValueError(f"{label}: no finite daily returns.")
        if label in labels:
            raise ValueError(f"Duplicate histogram run label: {label!r}.")
        labels.add(label)
        panel_title = label if custom else f"Return distribution: {label}"
        if layout == "grid":
            charts[label] = ChartSpec(
                theme=resolved_theme, title_space=_RETURN_TITLE_SPACE,
            ).add_panel(
                Histogram(
                    id="daily-returns", weight=1, title=panel_title,
                    values=returns.tolist(), bins=bins, color="#16877a",
                    show_mean=True, format_x="pct1",
                    x_label="Daily return", y_label="Number of days",
                )
            )
            return
        spec.add_panel(Histogram(
            id=f"distribution_{len(spec.panels)}", weight=1,
            title=panel_title,
            values=returns.tolist(),
            bins=bins, format_x="pct2",
        ))

    spans = {}
    strategies = {}
    distributions = {}
    for _, label, source, run, _ in runs:
        if run_label is None:
            strategies[label] = source.algorithm_id or label
        else:
            custom = run_label(source.algorithm_id, run)
            if not isinstance(custom, str) or not custom.strip():
                raise ValueError("run_label must return a nonempty string.")
            strategies[label] = custom
        distributions[label] = _daily_returns(run).dropna()
        if quotes:
            spans[run.backtest_start_date, run.backtest_end_date] = None

    if run_label is None:
        strategies = _strategy_legend_labels(strategies, reserved=quotes)
    for label, returns in distributions.items():
        add_histogram(strategies[label], returns, custom=run_label is not None)

    for name, prices in quotes.items():
        for start, end in spans:
            label = name if len(spans) == 1 else (
                f"{name} [{start.isoformat()} to {end.isoformat()}]"
            )
            closes = prices.loc[start:end].resample("1D").last()
            add_histogram(label, closes.pct_change(fill_method=None).dropna())

    if layout == "grid":
        return ChartCanvas(
            title or "Daily return distributions", charts,
            layout="grid", columns=3,
            chart_height=320 if chart_height is None else chart_height,
            selector={"type": "checkboxes", "label": "Runs"},
            selected=list(charts),
        )
    if title and len(spec.panels) == 1:
        spec.panels[0].title = title
    return spec.validate()


return_distribution_chart = create_return_distribution_chart
