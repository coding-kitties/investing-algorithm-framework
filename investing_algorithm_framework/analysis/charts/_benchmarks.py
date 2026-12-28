"""Shared benchmark inputs and price-return calculations."""

from datetime import datetime
from typing import Literal, Mapping, Sequence

import numpy as np
import pandas as pd

from .._chart_data import history_series


Benchmarks = Sequence[Mapping[str, pd.Series]]
BenchmarkLabels = Sequence[Mapping[str, str]]


def _keyed_items(groups: Sequence[Mapping[str, object]], name: str):
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes)):
        raise TypeError(f"{name} must be a sequence of mappings.")
    seen = set()
    for group in groups:
        if not isinstance(group, Mapping):
            raise TypeError(f"{name} must contain mappings.")
        for key, value in group.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"{name} keys must be nonempty strings.")
            if key in seen:
                raise ValueError(f"Duplicate {name} key: {key!r}.")
            seen.add(key)
            yield key, value


def _resolve_benchmarks(
    benchmarks: Benchmarks | None, benchmark_labels: BenchmarkLabels | None,
    *, benchmark: pd.Series | None = None, benchmark_label: str = "Benchmark",
) -> dict[str, pd.Series]:
    if benchmark is not None:
        if benchmarks is not None or benchmark_labels is not None:
            raise ValueError("Use either benchmark or benchmarks, not both.")
        benchmarks = [{"benchmark": benchmark}]
        benchmark_labels = [{"benchmark": benchmark_label}]
    prices = dict(_keyed_items(benchmarks if benchmarks is not None else (), "benchmarks"))
    labels = dict(_keyed_items(
        benchmark_labels if benchmark_labels is not None else (), "benchmark_labels",
    ))
    if labels.keys() - prices.keys():
        raise ValueError("benchmark_labels contains keys not present in benchmarks.")
    resolved = {}
    for key, series in prices.items():
        if not isinstance(series, pd.Series) or not isinstance(series.index, pd.DatetimeIndex):
            raise TypeError(f"{key}: benchmark must be a pandas Series with a DatetimeIndex.")
        label = labels.get(key, key)
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"{key}: benchmark label must be a nonempty string.")
        if label in resolved:
            raise ValueError(f"Duplicate benchmark label: {label!r}.")
        resolved[label] = series
    return resolved


def _return_benchmark_quotes(benchmarks: dict[str, pd.Series]) -> dict[str, pd.Series]:
    quotes = {}
    for label, series in benchmarks.items():
        cleaned = history_series(
            ((value, time) for time, value in series.items()), label, finite=True,
        )
        if cleaned.empty or (cleaned <= 0).any():
            raise ValueError(f"{label}: benchmark needs positive price observations.")
        quotes[label] = cleaned
    return quotes


def _aligned_benchmarks(
    curves: Mapping[str, pd.Series], benchmarks: Benchmarks | None,
    benchmark_labels: BenchmarkLabels | None,
):
    quotes = _return_benchmark_quotes(
        _resolve_benchmarks(benchmarks, benchmark_labels)
    )
    if not quotes:
        return
    times = pd.concat(list(curves.values()), axis=1).sort_index().index
    for label, prices in quotes.items():
        if label in curves:
            raise ValueError(f"Duplicate chart label: {label!r}.")
        values = prices.reindex(times, method="ffill")
        if values.isna().all():
            raise ValueError(
                f"{label}: no quotes available at chart timestamps."
            )
        yield label, values


def _benchmark_period_returns(
    quotes: pd.Series, start: datetime, end: datetime,
    period: Literal["monthly", "yearly"],
) -> pd.Series:
    start_time, end_time = pd.Timestamp(start), pd.Timestamp(end)
    buckets = pd.period_range(
        start_time.tz_convert(None), end_time.tz_convert(None),
        freq="M" if period == "monthly" else "Y",
    )
    closes = pd.DatetimeIndex(buckets.end_time).tz_localize("UTC")
    bounds = pd.DatetimeIndex([start_time, *closes[:-1], end_time])
    positions = quotes.index.get_indexer(bounds, method="pad")
    values = np.full(len(buckets), np.nan)
    for i, (opening, closing) in enumerate(zip(positions, positions[1:])):
        # A carried quote can anchor a return but cannot establish a flat period.
        if 0 <= opening < closing:
            values[i] = quotes.iloc[closing] / quotes.iloc[opening] - 1
    if np.isinf(values).any():
        raise ValueError("Benchmark return exceeds the finite numeric range.")
    return pd.Series(values, index=buckets)


def _append_benchmark_rows(
    matrix: pd.DataFrame, quotes: dict[str, pd.Series],
    spans: Sequence[tuple[datetime, datetime]],
    period: Literal["monthly", "yearly"],
) -> pd.DataFrame:
    rows = []
    labels = set(matrix.index)
    for label, series in quotes.items():
        for start, end in spans:
            name = (
                label if len(spans) == 1
                else f"{label} [{start.isoformat()} to {end.isoformat()}]"
            )
            if name in labels:
                raise ValueError(f"Benchmark row label conflicts with another row: {name!r}.")
            labels.add(name)
            rows.append(_benchmark_period_returns(series, start, end, period).rename(name))
    return pd.concat([matrix, pd.DataFrame(rows)]) if rows else matrix
