"""Build window dashboards from recorded monthly or yearly returns."""

from calendar import month_abbr
from datetime import date
from math import prod
from typing import Literal

import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec, Heatmap

from .._chart_data import window_runs
from ._benchmarks import (
    BenchmarkLabels, Benchmarks, _resolve_benchmarks, _return_benchmark_quotes,
)
from ._common import ChartTheme, _resolve_theme
from ._window_canvas import (
    WindowCharts, WindowLayout, _WindowChartCanvas, _validate_window_canvas,
)
from .returns_chart import _return_matrix


def _is_partial_year(year: int, start: date, end: date) -> bool:
    return start > date(year, 1, 1) or end < date(year, 12, 31)


def _monthly_blocks(matrix: pd.DataFrame, years: range, start: date, end: date):
    blocks = []
    for year in years:
        months = pd.period_range(f"{year}-01", periods=12, freq="M")
        first_month = start.month if year == start.year else 1
        last_month = end.month if year == end.year else 12
        covered = matrix.reindex(columns=months[first_month - 1:last_month])
        totals = [
            prod(1 + value for value in row) - 1
            if all(pd.notna(row)) else None
            for row in covered.to_numpy()
        ]
        block = covered.reindex(columns=months)
        block.columns = (
            [f"{label} {year}" for label in month_abbr[1:]] if len(years) > 1
            else month_abbr[1:]
        )
        label = f"Year {year}" if len(years) > 1 else "Year"
        if _is_partial_year(year, start, end):
            label += " (partial)"
        block[label] = totals
        blocks.append(block)
    return pd.concat(blocks, axis=1)


def _window_returns_heatmap(
    windows: WindowCharts, *, period: Literal["monthly", "yearly"],
    strategy_labels: bool, theme: ChartTheme, layout: WindowLayout,
    chart_height: int | None, height: int,
    benchmarks: Benchmarks | None, benchmark_labels: BenchmarkLabels | None,
) -> ChartCanvas:
    _validate_window_canvas(layout, height, chart_height)
    resolved_theme = _resolve_theme(theme)
    quotes = _return_benchmark_quotes(_resolve_benchmarks(benchmarks, benchmark_labels))
    charts = {}
    for name, (backtests, daterange) in windows.items():
        matrix, spans = _return_matrix(
            window_runs(backtests), period, strategy_labels, daterange,
            benchmark_quotes=quotes,
        )
        start = daterange.start_date.date()
        end = daterange.end_date.date()
        years = range(start.year, end.year + 1)
        suffixes = None
        if period == "monthly":
            matrix = _monthly_blocks(matrix, years, start, end)
        else:
            matrix = matrix.reindex(columns=pd.period_range(
                str(start.year), str(end.year), freq="Y",
            ))
            matrix.columns = [str(year) for year in years]
            suffixes = [
                [
                    " (partial)" if pd.notna(value) and _is_partial_year(
                        year, run_start.date(), run_end.date(),
                    ) else None
                    for year, value in zip(years, row)
                ]
                for (run_start, run_end), row in zip(spans, matrix.to_numpy())
            ]
        panel = Heatmap(
            id=f"{period}_returns", weight=1, title=name,
            rows=matrix.index.tolist(), cols=matrix.columns.tolist(),
            values=matrix.to_numpy().tolist(), format="pct1",
            range=0.35, color_scale=("#c95c68", "#202530", "#16877a"),
        )
        # The local newer binding supports a wider row-label gutter.
        if hasattr(panel, "row_label_width"):
            setattr(panel, "row_label_width", 240)
        if suffixes is not None and any(any(row) for row in suffixes):
            if hasattr(panel, "cell_label_suffixes"):
                setattr(panel, "cell_label_suffixes", suffixes)
            else:
                # Finterion 1.8 can annotate headers but not individual cells.
                panel.cols = [
                    (
                        f"{col} (includes partial)" if any(
                            suffix is None and pd.notna(value)
                            for suffix, value in zip(column, matrix[col])
                        ) else f"{col} (partial)"
                    ) if any(column) else col
                    for col, column in zip(panel.cols, zip(*suffixes))
                ]
        charts[name] = ChartSpec(theme=resolved_theme).add_panel(panel).validate()
    return _WindowChartCanvas(
        f"{period.title()} returns by window", charts, layout=layout,
        height=height, chart_height=720 if chart_height is None else chart_height,
    )
