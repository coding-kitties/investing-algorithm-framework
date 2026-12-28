"""Standalone equity chart helpers."""

from typing import Iterable

import numpy as np
import pandas as pd
from finterion_charts import ChartCanvas, ChartSpec, Indicator

from investing_algorithm_framework.domain import (
    Backtest, BacktestDateRange, BacktestEngine, BacktestRun, WindowPart,
)
from investing_algorithm_framework.domain.backtesting.backtest_utils import (
    BacktestIndex,
)
from investing_algorithm_framework.services.metrics.equity_curve import \
    get_equity_curve
from .._chart_data import BacktestSource, selected_runs, window_runs
from ._window_canvas import (
    WindowLayout, _WindowChartCanvas, _validate_window_canvas,
)
from ._benchmarks import BenchmarkLabels, Benchmarks, _resolve_benchmarks
from ._common import (
    ChartTheme, _EQUITY_COLORS, _resolve_theme, _strategy_legend_labels,
)


def _prepare_equity_curve(
    equity: Iterable[tuple[object, object]],
    daterange: BacktestDateRange,
    label: str,
    *,
    normalize: bool,
    include_prior: bool = False,
) -> pd.Series:
    frame = pd.DataFrame(equity, columns=["value", "datetime"])
    frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True)
    if frame["datetime"].isna().any():
        raise ValueError(f"{label}: invalid equity timestamp.")
    frame = frame.sort_values("datetime")
    prior = frame.loc[
        frame["datetime"] < daterange.start_date
    ] if include_prior else None
    frame = frame.loc[frame["datetime"].between(
        daterange.start_date, daterange.end_date,
    )]
    if prior is not None and not prior.empty:
        prior = prior.loc[prior["datetime"] == prior["datetime"].iloc[-1]]
        frame = pd.concat([prior, frame])
    if frame.empty:
        raise ValueError(f"{label}: no equity observations in daterange.")
    values = pd.to_numeric(
        frame["value"], errors="raise",
    ).to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"{label}: equity must be finite.")
    frame["value"] = values
    frame = frame.drop_duplicates(subset=["datetime", "value"])
    values = frame["value"].to_numpy(dtype=float)
    if normalize and values[0] <= 0:
        raise ValueError(
            f"{label}: initial selected equity must be "
            "positive for normalization."
        )
    times = pd.DatetimeIndex(frame["datetime"]).to_numpy(
        dtype="datetime64[ms]",
    ).astype("int64")
    if len(np.unique(times)) != len(times):
        raise ValueError(
            f"{label}: duplicate equity timestamps at millisecond resolution."
        )
    if normalize:
        values = values / values[0]
        if not np.isfinite(values).all():
            raise ValueError(f"{label}: normalized equity must be finite.")
    return pd.Series(values, index=times)


class _SizedEquityChart(ChartSpec):
    def show(self, **kwargs) -> str:
        kwargs.setdefault("height", self.display.chart_min_height)
        return super().show(**kwargs)


def create_equity_chart(
    backtests: BacktestSource | None = None,
    *,
    backtest: Backtest | None = None,
    title: str | None = None,
    window_name: str | None = None,
    window_part: WindowPart | str | None = None,
    engine: BacktestEngine | str | None = None,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    theme: ChartTheme = "finterion-light",
    chart_height: int | None = None,
    height: int = 720,
    layout: WindowLayout = "single",
) -> ChartSpec | ChartCanvas:
    """Overlay strategies per window, using a canvas for multiple windows."""
    return _equity_views(
        backtests, backtest, title=title, window_name=window_name,
        window_part=window_part, engine=engine, theme=theme,
        references=_resolve_benchmarks(benchmarks, benchmark_labels),
        chart_height=chart_height, height=height, layout=layout,
    )


def _equity_views(
    backtests, backtest, *, title, window_name, window_part, engine, theme,
    references, chart_height, height, layout, add_drawdown=None,
    normalize=True, strategy_labels=True,
):
    _validate_window_canvas(layout, height, None)
    if chart_height is not None and (
        isinstance(chart_height, bool) or not isinstance(chart_height, int)
        or chart_height <= 0
    ):
        raise ValueError("chart_height must be a positive integer in pixels.")
    groups = {}
    for name, label, bt, run, _ in window_runs(
        backtests, backtest, engine=engine, window_name=window_name,
        window_part=window_part,
    ):
        groups.setdefault(name, []).append((label, bt, run))
    if references and not normalize:
        raise ValueError("Benchmark overlays require normalize=True.")
    charts = {}
    for name, runs in groups.items():
        dates = BacktestDateRange(
            min(run.backtest_start_date for _, _, run in runs),
            max(run.backtest_end_date for _, _, run in runs),
        )
        chart = _render_equity(
            runs, dates, references=references, normalize=normalize,
            strategy_labels=strategy_labels, theme=theme,
            chart_height=chart_height if len(groups) == 1 else None,
        )
        if title and len(groups) == 1:
            chart.panels[0].title = title
        if add_drawdown:
            chart = add_drawdown(chart, runs, dates, strategy_labels, theme)
        charts[name] = chart
    if len(charts) == 1:
        return next(iter(charts.values()))
    return _WindowChartCanvas(
        title or ("Equity and drawdown" if add_drawdown else "Equity"),
        charts, height=height, chart_height=chart_height or 720, layout=layout,
    )


def create_layered_equity_chart(
    backtests: Backtest | BacktestIndex | Iterable[Backtest],
    daterange: BacktestDateRange,
    *,
    normalize: bool = True,
    benchmark: pd.Series | None = None,
    benchmark_label: str = "Benchmark",
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    strategy_labels: bool = False,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Overlay equity curves for runs overlapping a date range.

    Args:
        backtests: A Backtest, an iterable of Backtests, or a BacktestIndex.
            An index loads each referenced bundle once, one at a time.
            All studies and both engines in those bundles are considered.
        daterange: Inclusive UTC range used to select equity observations.
        normalize: Normalize each curve to 1 at its first selected observation.
            False keeps absolute portfolio values in each run's quote currency.
            Both modes use a linear axis, not a logarithmic scale.
        benchmark: Optional values indexed by DatetimeIndex, available only
            with normalize=True. The last available quote is sampled at each
            chart timestamp, including a supplied quote before daterange.
            The first available sampled value is normalized to 1. Quotes are
            carried forward through market closures, never filled backward
            from the future. No benchmark data is downloaded by this helper.
        benchmark_label: Legend label for the benchmark overlay.
        benchmarks: Price series keyed by ID, e.g. ``[{"btc": close}]``.
            Use instead of ``benchmark``. Each line is normalized separately.
        benchmark_labels: Optional display labels keyed by benchmark ID.
        strategy_labels: Use strategy IDs alone when they uniquely identify
            plotted runs. Otherwise keep their full run labels.

    Returns:
        A validated Finterion ChartSpec with one panel and a labeled line
        per overlapping run. Normalized curves start at 1; absolute curves
        retain their original values. Missing observations remain gaps,
        without interpolation or extending a run beyond its recorded history.
        Identical repeated observations, including duplicate opening
        snapshots from the vector engine, are collapsed.
        The shared vertical range includes all selected curves.

        Use display_in_jupyter() in notebooks or show() in Python scripts.
        No chart is displayed or file written by this function.

    Raises:
        TypeError: If inputs are not supported backtest/date-range objects,
            normalize is not a bool, or benchmark has an unsupported
            type/index.
        ValueError: If no runs overlap, selected equity is missing/invalid,
            timestamps conflict or collide at millisecond resolution, or an
            initial selected equity value is not positive when normalizing,
            the padded equity range cannot be represented as finite bounds,
            or a benchmark is invalid/unavailable or used in absolute mode.

    Stored equity metrics are preferred; portfolio snapshots are used when
    equity metrics are absent. Normalization compares portfolio value, not
    cash-flow-adjusted returns. Inputs and persisted metrics are not mutated.
    Compare runs with the same quote currency when using absolute values.
    """
    if not isinstance(normalize, bool):
        raise TypeError("normalize must be a bool.")
    if not isinstance(daterange, BacktestDateRange):
        raise TypeError("daterange must be a BacktestDateRange.")
    references = _resolve_benchmarks(
        benchmarks, benchmark_labels, benchmark=benchmark, benchmark_label=benchmark_label,
    )
    if references and not normalize:
        raise ValueError("Benchmark overlays require normalize=True.")
    return _render_equity(
        ((label, bt, run)
         for label, bt, _, _, run in selected_runs(backtests)),
        daterange, references=references, normalize=normalize,
        strategy_labels=strategy_labels, theme=theme,
    )


def _render_equity(
    runs: Iterable[tuple[str, Backtest, BacktestRun]],
    daterange: BacktestDateRange,
    *,
    references: dict[str, pd.Series],
    normalize: bool,
    strategy_labels: bool,
    theme: ChartTheme,
    chart_height: int | None = None,
) -> ChartSpec:
    curves: dict[str, pd.Series] = {}
    labels: list[str] = []
    strategies: dict[str, str] = {}
    for label, backtest, run in runs:
        if run.backtest_end_date < daterange.start_date \
                or run.backtest_start_date > daterange.end_date:
            continue
        metrics = run.backtest_metrics
        if metrics is not None and metrics.equity_curve:
            equity = list(metrics.equity_curve)
        else:
            equity = get_equity_curve(list(run.portfolio_snapshots))
        name = f"equity_{len(curves)}"
        curves[name] = _prepare_equity_curve(
            equity, daterange, label, normalize=normalize,
        )
        labels.append(label)
        if strategy_labels:
            strategies[label] = backtest.algorithm_id or label

    if not curves:
        raise ValueError("No backtest runs overlap daterange.")

    if strategy_labels:
        labels = list(_strategy_legend_labels(
            strategies, reserved=references,
        ).values())
    aligned = pd.concat(curves, axis=1).sort_index()
    equity_count = len(curves)
    for index, (label, series) in enumerate(references.items()):
        if label in labels:
            raise ValueError(f"Benchmark legend label conflicts with another line: {label!r}.")
        prices = _prepare_equity_curve(
            [(value, timestamp) for timestamp, value in series.items()],
            daterange, label, normalize=False, include_prior=True,
        )
        sampled = prices.reindex(aligned.index, method="ffill")
        available = sampled.dropna()
        if available.empty:
            raise ValueError(
                f"{label}: no quotes available at chart timestamps."
            )
        if available.iloc[0] <= 0:
            raise ValueError(
                f"{label}: initial sampled value must be positive."
            )
        sampled = sampled / available.iloc[0]
        if not np.isfinite(sampled.dropna().to_numpy()).all():
            raise ValueError(
                f"{label}: normalized benchmark must be finite."
            )
        name = "benchmark" if index == 0 else f"benchmark_{index}"
        aligned[name] = sampled
        curves[name] = sampled
        labels.append(label)
    # Finterion otherwise scales this panel from only its primary line.
    minimum = float(aligned.min().min())
    maximum = float(aligned.max().max())
    padding = 0.02 if normalize else max(abs(minimum), abs(maximum), 1) * 0.02
    y_range = (
        minimum - padding, maximum + padding,
    )
    if not np.isfinite(y_range).all():
        raise ValueError("Equity range is too large to render with padding.")
    spec_type = ChartSpec if chart_height is None else _SizedEquityChart
    spec = spec_type(
        theme=_resolve_theme(theme), grid="horizontal", show_legend=True,
        initial_zoom={"x": 100}, chart_min_height=chart_height,
    )
    # Finterion requires OHLC anchors for a shared time axis; no price
    # panel is rendered, so these anchors are not plotted as equity.
    anchors = np.ones(len(aligned))
    spec.with_bars(
        time=aligned.index.to_numpy(), open=anchors, high=anchors,
        low=anchors, close=anchors,
    )
    overlays = []
    for index, name in enumerate(curves):
        spec.with_column(name, aligned[name].to_numpy())
        if index:
            overlays.append(Indicator(
                values=name, kind="line", label=labels[index], id=name,
                color=(
                    "#64748b" if index == equity_count
                    else _EQUITY_COLORS[index % len(_EQUITY_COLORS)]
                ),
            ))
    spec.add_panel(Indicator.panel(
        id="equity", weight=1, values="equity_0", kind="line",
        color=_EQUITY_COLORS[0], label=labels[0],
        title=(
            "Normalized Equity (start = 1)" if normalize else "Absolute Equity"
        ),
        ref_lines=[1] if normalize else None,
        overlays=overlays, y_range=y_range,
    ))
    return spec.validate()


equity_chart = create_layered_equity_chart
