"""Standalone calendar returns chart helpers."""

import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec, Heatmap

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, WindowPart,
)
from .._chart_data import BacktestSource, window_runs
from ._benchmarks import (
    BenchmarkLabels, Benchmarks,
    _resolve_benchmarks, _return_benchmark_quotes,
)
from ._common import (
    ChartTheme, _RETURN_TITLE_SPACE, _resolve_theme, _validate_chart_height,
)
from ._window_canvas import _window_view
from .returns_chart import _return_matrix


def create_calendar_returns_chart(
    backtests: BacktestSource | None = None, *,
    backtest: Backtest | None = None, title: str | None = None,
    engine: BacktestEngine | str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    chart_height: int | None = None, theme: ChartTheme = "finterion-light",
    strategy_labels: bool = True,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
) -> ChartSpec | ChartCanvas:
    """Show one calendar heatmap per selected run; missing months stay null.

    Optional ``benchmarks=[{"btc": close_prices}]`` adds a separate calendar
    panel per price series and distinct run date range.
    ``benchmark_labels`` optionally renames panels by benchmark ID.
    """
    _validate_chart_height(chart_height)
    runs = window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    )
    references = _return_benchmark_quotes(
        _resolve_benchmarks(benchmarks, benchmark_labels)
    )
    return _window_view(
        runs, title or "Calendar returns", chart_height,
        lambda group: _calendar_chart(
            group, references, strategy_labels, title, theme, chart_height,
        ),
    )


def _calendar_chart(
    runs, references, strategy_labels, title, theme, chart_height,
) -> ChartSpec:
    matrix, _ = _return_matrix(
        runs, "monthly", strategy_labels, benchmark_quotes=references,
    )
    run_count = len(runs)
    first_year = matrix.columns.min().year
    last_year = matrix.columns.max().year
    years = range(first_year, last_year + 1)
    cols = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    spec = ChartSpec(
        theme=_resolve_theme(theme), chart_min_height=chart_height,
        title_space=_RETURN_TITLE_SPACE,
    )
    periods = pd.period_range(f"{first_year}-01", f"{last_year}-12", freq="M")
    matrix = matrix.reindex(columns=periods)
    for index, (name, returns) in enumerate(matrix.iterrows()):
        panel_title = f"{name}: monthly returns"
        if index < run_count:
            panel_id = "calendar" if index == 0 else f"calendar_{index}"
            panel_title = f"{title or 'Calendar returns'}: {name}"
            if title and run_count == 1:
                panel_title = title
        else:
            panel_id = f"benchmark_{index - run_count}"
        spec.add_panel(Heatmap(
            id=panel_id, weight=1, title=panel_title,
            rows=[str(year) for year in years], cols=cols, format="pct2",
            values=returns.to_numpy().reshape(len(years), 12).tolist(),
        ))
    return spec.validate()


calendar_returns_chart = create_calendar_returns_chart
