"""Standalone returns chart helpers."""

from datetime import datetime
from typing import Literal

import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec, Heatmap, VBar

from investing_algorithm_framework.domain import (
    Backtest, BacktestDateRange, BacktestEngine, WindowPart,
)

from .._chart_data import BacktestSource, window_runs
from ._benchmarks import (
    BenchmarkLabels, Benchmarks, _append_benchmark_rows, _resolve_benchmarks,
    _return_benchmark_quotes,
)
from ._common import (
    ChartTheme, _periodic_returns, _resolve_theme, _strategy_legend_labels,
    _RETURN_TITLE_SPACE, _validate_chart_height,
)
from ._window_canvas import _window_view


def _return_matrix(
    runs, period: Literal["monthly", "yearly"],
    strategy_labels: bool, daterange: BacktestDateRange | None = None,
    *, benchmark_quotes: dict[str, pd.Series] | None = None,
) -> tuple[pd.DataFrame, list[tuple[datetime, datetime]]]:
    frequency = "M" if period == "monthly" else "Y"
    rows = []
    strategies = {}
    spans = []
    for _, label, backtest, run, _ in runs:
        if daterange is not None and not (
            daterange.start_date <= run.backtest_start_date
            and run.backtest_end_date <= daterange.end_date
        ):
            continue
        series = _periodic_returns(run, period).dropna()
        if series.empty:
            raise ValueError(f"{label}: no finite {period} returns.")
        periods = series.index.tz_localize(None).to_period(frequency)
        if periods.has_duplicates:
            unit = "month" if period == "monthly" else "year"
            raise ValueError(f"{label}: multiple returns in the same {unit}.")
        rows.append(pd.Series(series.to_numpy(), index=periods, name=label))
        spans.append((run.backtest_start_date, run.backtest_end_date))
        if strategy_labels:
            strategies[label] = backtest.algorithm_id or label
    if not rows:
        raise ValueError("No complete backtest runs within the window date range.")
    matrix = pd.concat(rows, axis=1).T
    if strategy_labels:
        matrix = matrix.rename(index=_strategy_legend_labels(
            strategies, reserved=benchmark_quotes or (),
        ))
    if benchmark_quotes:
        ranges = (
            [(daterange.start_date, daterange.end_date)] if daterange
            else list(dict.fromkeys(spans))
        )
        matrix = _append_benchmark_rows(matrix, benchmark_quotes, ranges, period)
        spans.extend(span for _ in benchmark_quotes for span in ranges)
    return matrix, spans


def create_returns_chart(
    backtests: BacktestSource | None = None, *, period="monthly", kind="bar",
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None,
    strategy_labels=True, theme: ChartTheme = "finterion-light",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec:
    """Plot recorded periodic returns as bars or a comparison heatmap.

    Bars omit unavailable periods; heatmap cells for missing periods stay null.
    Yearly values are recorded per run and may cover only part of a year.
    Set ``strategy_labels=False`` to keep full run labels.
    Values are stored fractions and displayed as percentages.
    In heatmap mode, supply benchmarks as ``[{"btc": close_prices}]`` and
    optional labels keyed by the same IDs. A benchmark gets one row per
    distinct run date range so unrelated partial periods aren't combined.
    """
    if period not in ("monthly", "yearly"):
        raise ValueError("period must be monthly or yearly.")
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    return _periodic_chart(
        runs, period=period, kind=kind, title=title, theme=theme,
        chart_height=chart_height, strategy_labels=strategy_labels,
        benchmarks=benchmarks, benchmark_labels=benchmark_labels,
    )


def _periodic_chart(
    runs, *, period, kind, title, theme, chart_height, strategy_labels,
    benchmarks, benchmark_labels,
) -> ChartSpec:
    if kind not in ("bar", "heatmap"):
        raise ValueError("kind must be bar or heatmap.")
    if kind == "bar" and (
        benchmarks is not None or benchmark_labels is not None
    ):
        raise ValueError('Benchmarks require kind="heatmap".')
    _validate_chart_height(chart_height)
    spec = ChartSpec(
        theme=_resolve_theme(theme), chart_min_height=chart_height,
        title_space=_RETURN_TITLE_SPACE,
    )
    if kind == "heatmap":
        quotes = _return_benchmark_quotes(_resolve_benchmarks(benchmarks, benchmark_labels))
        matrix, _ = _return_matrix(
            runs, period, strategy_labels, benchmark_quotes=quotes,
        )
        periods = pd.period_range(
            matrix.columns.min(), matrix.columns.max(),
            freq="M" if period == "monthly" else "Y",
        )
        return spec.add_panel(Heatmap(
            id=f"{period}_returns", weight=1,
            title=title or f"{period.title()} returns by run",
            rows=matrix.index.tolist(), cols=periods.astype(str).tolist(),
            values=matrix.reindex(columns=periods).to_numpy().tolist(),
            format="pct2",
        )).validate()
    strategies = {}
    for index, (_, label, source, run, _) in enumerate(runs):
        strategies[label] = source.algorithm_id or label
        series = _periodic_returns(run, period).dropna()
        if series.empty:
            raise ValueError(f"{label}: no finite {period} returns.")
        spec.add_panel(VBar(
            id=f"returns_{index}", weight=1,
            title=label,
            categories=series.index.strftime(
                "%Y-%m" if period == "monthly" else "%Y",
            ).tolist(),
            values=series.to_list(), format="pct2",
        ))
    labels = _strategy_legend_labels(strategies) if strategy_labels else {}
    for panel in spec.panels:
        label = labels.get(panel.title, panel.title)
        panel.title = f"{title or period.title() + ' returns'}: {label}"
    if title and len(spec.panels) == 1:
        spec.panels[0].title = title
    return spec.validate()


def create_monthly_returns_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    kind: Literal["heatmap", "bar"] = "heatmap",
    strategy_labels: bool = True, theme: ChartTheme = "finterion-light",
    chart_height: int | None = None, benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec | ChartCanvas:
    """Compare monthly returns with a dropdown for multiple windows."""
    return _periodic_windows(
        backtests, backtest, period="monthly", kind=kind, title=title,
        engine=engine, window_name=window_name, window_part=window_part,
        theme=theme, chart_height=chart_height,
        strategy_labels=strategy_labels,
        benchmarks=benchmarks, benchmark_labels=benchmark_labels,
    )


def create_yearly_returns_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    kind: Literal["heatmap", "bar"] = "heatmap",
    strategy_labels: bool = True, theme: ChartTheme = "finterion-light",
    chart_height: int | None = None, benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec | ChartCanvas:
    """Compare yearly returns with a dropdown for multiple windows."""
    return _periodic_windows(
        backtests, backtest, period="yearly", kind=kind, title=title,
        engine=engine, window_name=window_name, window_part=window_part,
        theme=theme, chart_height=chart_height,
        strategy_labels=strategy_labels,
        benchmarks=benchmarks, benchmark_labels=benchmark_labels,
    )


def _periodic_windows(
    backtests, backtest, *, period, kind, title, engine, window_name,
    window_part, theme, chart_height, strategy_labels, benchmarks,
    benchmark_labels,
):
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    return _window_view(
        runs, title or f"{period.title()} returns", chart_height,
        lambda group: _periodic_chart(
            group, period=period, kind=kind, title=title, theme=theme,
            chart_height=chart_height, strategy_labels=strategy_labels,
            benchmarks=benchmarks, benchmark_labels=benchmark_labels,
        ),
    )


returns_chart = create_returns_chart
