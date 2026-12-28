"""Shared selection and time-series preparation for standalone views."""

from typing import Iterable, Iterator

import numpy as np
import pandas as pd

from investing_algorithm_framework.domain import (
    Backtest, BacktestEngine, BacktestRun, WindowPart,
)
from investing_algorithm_framework.domain.backtesting.backtest_utils import (
    BacktestIndex, _engine_key, _window_names,
)
from investing_algorithm_framework.services.metrics.equity_curve import (
    get_equity_curve,
)


BacktestSource = Backtest | BacktestIndex | Iterable[Backtest]
WindowRun = tuple[str, str, Backtest, BacktestRun, str]


def sources(backtests: BacktestSource) -> Iterator[Backtest]:
    if isinstance(backtests, BacktestIndex):
        yield from backtests.iter_backtests()
    elif isinstance(backtests, Backtest):
        yield backtests
    else:
        for backtest in backtests:
            if not isinstance(backtest, Backtest):
                raise TypeError("backtests must contain Backtest objects.")
            yield backtest


def index_scope(index: BacktestIndex, algorithm, study, engine):
    frame = index.df
    mask = frame["algorithm_id"].eq(algorithm) if "algorithm_id" in frame \
        else pd.Series(True, index=frame.index)
    if "study_name" in frame:
        mask &= frame["study_name"].isna() | frame["study_name"].eq(study)
    if "engine_type" in frame:
        mask &= frame["engine_type"].isna() | frame["engine_type"].eq(engine)
    return frame.loc[mask]


def selected_runs(
    backtests: BacktestSource,
) -> Iterator[tuple[str, Backtest, str, str, BacktestRun]]:
    seen = set()
    for backtest in sources(backtests):
        for study in backtest.list_studies():
            for engine in ("vector", "event"):
                scope = index_scope(
                    backtests, backtest.algorithm_id, study, engine,
                ) if isinstance(backtests, BacktestIndex) else None
                if scope is not None and scope.empty:
                    continue
                for position, run in enumerate(
                    backtest.get_runs(engine, study=study),
                ):
                    if scope is not None and "universe_key" in scope \
                            and not scope["universe_key"].isna().any() \
                            and run.metadata.get("universe_key") not in set(
                                scope["universe_key"],
                            ):
                        continue
                    name = run.backtest_window.name \
                        or run.backtest_date_range_name \
                        or f"run {position + 1}"
                    label = (
                        f"{backtest.algorithm_id} / {study} / {engine} / "
                        f"{name} [{position + 1}]"
                    )
                    if label in seen:
                        raise ValueError(
                            f"Duplicate selected run identity: {label}. "
                            "Filter the index to unambiguous bundles."
                        )
                    seen.add(label)
                    yield label, backtest, study, engine, run


def window_runs(
    backtests: BacktestSource | None, backtest: Backtest | None = None, *,
    engine: BacktestEngine | str | None = None, window_name: str | None = None,
    window_part: WindowPart | str | None = None,
) -> Iterator[WindowRun]:
    if backtest is not None:
        if backtests is not None:
            raise ValueError("Provide either backtest or backtests, not both.")
        backtests = backtest
    if backtests is None:
        raise ValueError("No backtest selected.")
    if window_name is not None and (
        not isinstance(window_name, str) or not window_name.strip()
    ):
        raise ValueError("window_name must be a nonempty name.")
    part = WindowPart(window_part) if window_part is not None else None
    key = _engine_key(engine) if engine is not None else None
    found = False
    for label, bt, study, slot, run in selected_runs(backtests):
        if key is not None and key != slot:
            continue
        if part not in (None, WindowPart.BOTH) and run.window_role != part:
            continue
        names = _window_names(bt.studies[study], run)
        if window_name is not None and window_name not in names:
            continue
        name = window_name or (
            names[0] if names else
            f"{run.backtest_start_date} - {run.backtest_end_date}"
        )
        found = True
        yield name, label, bt, run, study
    if not found:
        raise ValueError("No backtest runs match the selection.")


def individual_run(backtests):
    matches = selected_runs(backtests)
    first = next(matches, None)
    if first is None:
        raise ValueError("No backtest runs match the selection.")
    if next(matches, None) is not None:
        raise ValueError(
            "Individual view requires exactly one run; pass a filtered "
            "BacktestIndex or backtest input containing one run."
        )
    return first


def history_series(history, label: str, *, finite: bool = False) -> pd.Series:
    frame = pd.DataFrame(history, columns=["value", "timestamp"])
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    if frame["timestamp"].isna().any():
        raise ValueError(f"{label}: invalid timestamp.")
    frame["value"] = pd.to_numeric(frame["value"], errors="raise")
    frame = frame.drop_duplicates().sort_values("timestamp")
    times = pd.DatetimeIndex(frame["timestamp"]).as_unit("ms").asi8
    if len(np.unique(times)) != len(times):
        raise ValueError(
            f"{label}: conflicting or sub-millisecond timestamps."
        )
    values = frame["value"].to_numpy(dtype=float)
    if finite and not np.isfinite(values).all():
        raise ValueError(f"{label}: values must be finite.")
    values[~np.isfinite(values)] = np.nan
    return pd.Series(values, index=pd.to_datetime(times, unit="ms", utc=True))


def equity_series(run: BacktestRun) -> pd.Series:
    metrics = run.backtest_metrics
    history = metrics.equity_curve if metrics is not None else ()
    if not history:
        history = get_equity_curve(list(run.portfolio_snapshots))
    series = history_series(history, "Equity", finite=True)
    if series.empty:
        raise ValueError("Equity history is unavailable for the selected run.")
    return series


def require_runs(backtests):
    found = False
    for item in selected_runs(backtests):
        found = True
        yield item
    if not found:
        raise ValueError("No backtest runs match the selection.")
