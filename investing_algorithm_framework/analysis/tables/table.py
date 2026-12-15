"""Standalone sortable Finterion tables with lazy summary access."""

import json
import math
from decimal import Decimal
from numbers import Integral, Real
from typing import Literal, Mapping, Sequence

import pandas as pd
from finterion_charts import TableSpec

from investing_algorithm_framework.domain import BacktestEngine, BacktestWindow
from investing_algorithm_framework.domain.backtesting.backtest_utils import (
    BacktestIndex,
)
from .._chart_data import BacktestSource, require_runs, sources
from ..charts._benchmarks import (
    BenchmarkLabels, Benchmarks, _resolve_benchmarks, _return_benchmark_quotes,
)
from ..charts._common import ChartTheme, _resolve_theme
from ..markdown import (
    DEFAULT_SUMMARY_METRIC_COLUMNS, DEFAULT_METRIC_COLUMNS,
    _PERCENT_RATIO_ATTRS,
)
from ._benchmark_metrics import _price_benchmark_records


_IDENTITY = ["Strategy", "Study", "Engine", "Window", "Role"]
_SUMMARY_DIAGNOSTIC_COLUMNS = [
    *DEFAULT_SUMMARY_METRIC_COLUMNS,
    ("duration_weighted_mean_window_sharpe_ratio", "Duration-Weighted Mean Window Sharpe", "{:.2f}"),
    ("duration_weighted_mean_window_sortino_ratio", "Duration-Weighted Mean Window Sortino", "{:.2f}"),
    ("duration_weighted_mean_window_calmar_ratio", "Duration-Weighted Mean Window Calmar", "{:.2f}"),
    ("duration_weighted_mean_window_annual_volatility", "Duration-Weighted Mean Window Volatility %", "{:.2f}"),
    ("portfolio_sharpe_ratio", "Portfolio Sharpe", "{:.2f}"),
    ("portfolio_sortino_ratio", "Portfolio Sortino", "{:.2f}"),
    ("portfolio_calmar_ratio", "Portfolio Calmar", "{:.2f}"),
    ("portfolio_annual_volatility", "Portfolio Volatility %", "{:.2f}"),
]
_COMPACT_SUMMARY_METRICS = {
    "duration_weighted_mean_window_cagr": "CAGR %",
    "duration_weighted_mean_window_sharpe_ratio": "Sharpe",
    "duration_weighted_mean_window_sortino_ratio": "Sortino",
    "duration_weighted_mean_window_calmar_ratio": "Calmar",
    "worst_window_max_drawdown": "Max DD %",
    "duration_weighted_mean_window_annual_volatility": "Volatility %",
    "profit_factor": "Profit Factor",
    "win_rate": "Win Rate %",
    "number_of_trades": "Trades",
}


class AnalysisTable(TableSpec):
    """Finterion table with stable, nonmutating numeric/date/text sorting."""

    def sort_by(self, column: str, *, descending: bool = False):
        if not isinstance(descending, bool):
            raise TypeError("descending must be a bool.")
        spec = self.to_dict()
        if column not in spec["columns"]:
            raise ValueError(f"Unknown table column: {column!r}")
        position = spec["columns"].index(column)
        present, missing = [], []
        for index, row in enumerate(spec["rows"]):
            value = row[position]
            target = missing if value is None or value == "Unavailable" \
                else present
            target.append(index)
        present.sort(
            key=lambda index: (
                isinstance(spec["rows"][index][position], str),
                spec["rows"][index][position],
            ), reverse=descending,
        )
        order = present + missing
        positions = {old: new for new, old in enumerate(order)}
        return AnalysisTable(
            spec["columns"], [spec["rows"][index] for index in order],
            title=spec["title"], theme=spec["theme"],
            branding=spec["branding"], page_size=spec.get("pageSize"),
            annotations=[
                {**note, "row": positions[note["row"]]}
                for note in spec.get("annotations", [])
            ],
        )


def _table(columns, rows, title, annotations=(), *, theme: ChartTheme):
    return AnalysisTable(
        columns, rows, title=title, theme=_resolve_theme(theme),
        page_size=50, annotations=annotations,
    )


def _summary_records(backtests):
    if isinstance(backtests, BacktestIndex):
        frame = backtests.df
        for _, row in frame.iterrows():
            metrics = {
                column[len("summary."):]: value
                for column, value in row.items()
                if column.startswith("summary.")
            }
            yield (
                [row.get("algorithm_id"), row.get("study_name"),
                 row.get("engine_type"), row.get("universe_key")],
                metrics,
            )
        return
    for backtest in sources(backtests):
        for study in backtest.list_studies():
            for engine in ("vector", "event"):
                summary = backtest.get_summary(engine, study=study)
                if summary is None:
                    continue
                yield (
                    [backtest.algorithm_id, study, engine, None],
                    vars(summary),
                )


def _coverage(metrics):
    coverage = metrics.get("statistic_coverage")
    if isinstance(coverage, str):
        coverage = json.loads(coverage)
    if coverage is None or (
        isinstance(coverage, float) and math.isnan(coverage)
    ):
        return {}
    if not isinstance(coverage, dict):
        raise ValueError("statistic_coverage must be a mapping.")
    return coverage


def _metric_cell(value, attribute):
    if value is None or pd.isna(value):
        return "Unavailable"
    if isinstance(value, bool):
        return "Unavailable"
    if not isinstance(value, (Real, Decimal)):
        raise TypeError(f"{attribute}: expected a numeric metric.")
    if not math.isfinite(value):
        return "Infinity" if attribute == "profit_factor" and value > 0 \
            else "Unavailable"
    value = int(value) if isinstance(value, Integral) else float(value)
    if attribute.endswith("_percentage") or attribute in _PERCENT_RATIO_ATTRS:
        value *= 100
    return value


def create_metrics_table(
    backtests: BacktestSource, *, level: Literal["summary", "run"] | None = None,
    metrics: Sequence[str] | None = None,
    benchmark: Mapping[str, float | None] | None = None,
    study: str | None = None,
    window: BacktestWindow | str | int | None = None,
    engine: BacktestEngine | str | None = None,
    precision: int | None = None,
    benchmarks: Benchmarks | None = None,
    benchmark_labels: BenchmarkLabels | None = None,
    title: str | None = None,
    theme: ChartTheme = "finterion-light",
) -> AnalysisTable:
    """Sortable strategy/benchmark metrics, preserving numeric sorting.

    Pass a BacktestIndex to use ``study``, ``window``, or ``engine``. A window
    can be an object, name, or zero-based position. With no explicit level,
    a window selects per-run metrics; otherwise the default is summary.
    Summaries without a window read only index rows. Run tables load selected
    runs but do not iterate equity/trade histories.
    The default summary shows common metrics and prefers aggregate rows.
    Pass ``metrics`` to select diagnostic columns and include universe rows.
    Percentage columns use percentage points. Missing/invalid values display
    Unavailable; legitimate positive-infinite profit factor displays Infinity.
    Recorded #661 coverage is attached as a cell annotation, including the
    denominator and missing-window reason. Old summaries remain unqualified:
    absence of coverage metadata is not evidence of full coverage.
    ``precision`` rounds displayed numeric metrics without changing their type.
    ``benchmark`` supplies comparable precomputed metrics. Alternatively,
    ``benchmarks=[{"btc": close_prices}]`` adds price-only comparisons over
    the selected run dates, optionally renamed with ``benchmark_labels``.
    Summary benchmark rows use independent windows, not a joined equity
    curve; trade-only metrics are unavailable for price series.
    ``title`` overrides the heading inside the table. ``theme`` accepts the
    same aliases and native theme names as the chart builders.
    """
    if level is None:
        level = "summary" if window is None else "run"
    if level not in ("summary", "run"):
        raise ValueError("level must be summary or run.")
    if precision is not None and (
        isinstance(precision, bool) or not isinstance(precision, int) or precision < 0
    ):
        raise ValueError("precision must be a nonnegative integer.")
    if benchmark is not None and (benchmarks is not None or benchmark_labels is not None):
        raise ValueError("Use either benchmark or benchmarks, not both.")
    quotes = _return_benchmark_quotes(_resolve_benchmarks(benchmarks, benchmark_labels))
    if study is not None or window is not None or engine is not None:
        if not isinstance(backtests, BacktestIndex):
            raise TypeError("study, window and engine selectors require a BacktestIndex.")
        if engine is not None:
            engine_name = (
                "event" if engine == "event"
                else BacktestEngine.from_value(engine).value
            )
            if engine_name == BacktestEngine.EVENT_DRIVEN.value:
                engine_name = "event"
            backtests = backtests.filter(lambda row: row["engine_type"] == engine_name)
        if study is not None or window is not None:
            backtests = backtests.filter(study=study, window=window)
    compact_summary = level == "summary" and metrics is None
    labels = {
        attr: title for attr, title, _ in (
            DEFAULT_METRIC_COLUMNS + _SUMMARY_DIAGNOSTIC_COLUMNS
        )
    }
    if compact_summary:
        labels.update(_COMPACT_SUMMARY_METRICS)
    if metrics is not None:
        attributes = list(metrics)
    elif compact_summary:
        attributes = list(_COMPACT_SUMMARY_METRICS)
    else:
        attributes = [attr for attr, _, _ in DEFAULT_METRIC_COLUMNS]
    if not attributes or any(not isinstance(attr, str) or not attr
                             for attr in attributes):
        raise ValueError("metrics must contain nonempty attribute names.")
    if len(set(attributes)) != len(attributes):
        raise ValueError("metrics must be unique.")
    identity = ["Strategy", "Study", "Engine", "Universe"] \
        if level == "summary" else _IDENTITY
    runs = list(require_runs(backtests)) if quotes else None
    records = (
        _summary_records(backtests) if level == "summary" else (
            ([bt.algorithm_id, study, engine, label, run.window_role],
             vars(run.backtest_metrics)
             if run.backtest_metrics is not None else {})
            for label, bt, study, engine, run
            in (runs if runs is not None else require_runs(backtests))
        )
    )
    records = list(records)
    if compact_summary:
        aggregate_scopes = {
            tuple(names[:3]) for names, _ in records if pd.isna(names[3])
        }
        records = [
            (names, values) for names, values in records
            if pd.isna(names[3]) or tuple(names[:3]) not in aggregate_scopes
        ]
        if all(pd.isna(names[3]) for names, _ in records):
            identity = identity[:3]
            records = [(names[:3], values) for names, values in records]
    columns = identity + [
        labels.get(attr, attr.replace("_", " ").title() + (
            " %" if attr.endswith("_percentage")
            or attr in _PERCENT_RATIO_ATTRS else ""
        )) for attr in attributes
    ]
    if benchmark is not None:
        records.append((
            ["Benchmark"] + [None] * (len(identity) - 1), benchmark,
        ))
    if runs is not None:
        records.extend(_price_benchmark_records(
            quotes, runs, level, include_universe="Universe" in identity,
        ))
    rows, annotations = [], []
    for names, values in records:
        row = [None if pd.isna(value) else value for value in names]
        coverage = _coverage(values)
        for attribute in attributes:
            cell = _metric_cell(values.get(attribute), attribute)
            row.append(round(cell, precision) if precision is not None and isinstance(cell, float)
                       else cell)
            note = coverage.get(attribute)
            if note:
                valid = note.get("valid_window_count")
                missing = note.get("missing_window_ids", [])
                description = (
                    f"{valid} of {valid + len(missing)} windows"
                    if valid is not None else "Incomplete window coverage"
                )
                annotations.append({
                    "row": len(rows), "column": len(row) - 1,
                    "severity": "warning",
                    "label": description,
                    "message": (
                        f"{description}; {note.get('reason', 'unavailable')}; "
                        f"missing window positions: {missing}"
                    ),
                    "code": "statistic_coverage",
                })
        rows.append(row)
    return _table(
        columns, rows, f"{level.title()} metrics" if title is None else title, annotations,
        theme=theme,
    )


def create_window_coverage_table(
    backtests, *, title: str | None = None, theme: ChartTheme = "finterion-light",
) -> AnalysisTable:
    """Summary-only evaluated/expected window counts and validity coverage."""
    return create_metrics_table(
        backtests, title=title, theme=theme, metrics=[
            "window_count_evaluated", "window_count_expected",
            "number_of_windows_with_trades",
        ],
    )


def create_study_results_table(
    backtests, *, title: str = "Study and window results",
    theme: ChartTheme = "finterion-light",
) -> AnalysisTable:
    """Results by study/engine/window, including train/test dates and role."""
    columns = _IDENTITY + [
        "Train start", "Train end", "Test start", "Test end",
        "Metrics available", "Return %", "Sharpe",
    ]
    rows = []
    for label, bt, study, engine, run in require_runs(backtests):
        window = run.backtest_window
        train, test = window.train_range, window.test_range
        metrics = run.backtest_metrics
        rows.append([
            bt.algorithm_id, study, engine, label, run.window_role,
            train.start_date, train.end_date,
            test.start_date if test else None, test.end_date if test else None,
            metrics is not None,
            _metric_cell(
                getattr(metrics, "total_net_gain_percentage", None),
                "total_net_gain_percentage",
            ),
            _metric_cell(
                getattr(metrics, "sharpe_ratio", None), "sharpe_ratio",
            ),
        ])
    return _table(columns, rows, title, theme=theme)


def create_trades_table(
    backtests, *, title: str = "Trades", theme: ChartTheme = "finterion-light",
) -> AnalysisTable:
    """Recorded trades, with direction, status, fees and realized net gain."""
    columns = _IDENTITY + [
        "Trade ID", "Symbol", "Quote currency", "Direction", "Status",
        "Opened", "Closed", "Entry price", "Quantity", "Net gain", "Fees",
    ]
    rows = []
    for label, bt, study, engine, run in require_runs(backtests):
        for trade in run.trades:
            rows.append([
                bt.algorithm_id, study, engine, label, run.window_role,
                trade.id, trade.target_symbol, trade.trading_symbol,
                "Short" if trade.is_short else "Long", trade.status,
                trade.opened_at, trade.closed_at, trade.open_price,
                trade.amount, trade.net_gain, trade.total_fees,
            ])
    return _table(columns, rows, title, theme=theme)


def create_orders_table(
    backtests, *, title: str = "Submitted orders vs recorded fills",
    theme: ChartTheme = "finterion-light",
) -> AnalysisTable:
    """Submitted orders and recorded cumulative fills (not a fill ledger)."""
    columns = _IDENTITY + [
        "Order ID", "Symbol", "Quote currency", "Side", "Type", "Status",
        "Submitted", "Last updated", "Price", "Requested quantity",
        "Filled quantity", "Remaining quantity", "Fee", "Fee currency",
    ]
    rows = []
    for label, bt, study, engine, run in require_runs(backtests):
        for order in run.orders:
            rows.append([
                bt.algorithm_id, study, engine, label, run.window_role,
                order.id, order.target_symbol, order.trading_symbol,
                order.order_side, order.order_type, order.status,
                order.created_at, order.updated_at, order.price, order.amount,
                order.filled, order.remaining, order.order_fee,
                order.order_fee_currency,
            ])
    return _table(columns, rows, title, theme=theme)


def create_protective_rules_table(
    backtests, *, title: str = "Stop-loss and take-profit rules",
    theme: ChartTheme = "finterion-light",
) -> AnalysisTable:
    """Stop-loss/take-profit thresholds, trigger state and recorded sales."""
    columns = _IDENTITY + [
        "Trade ID", "Symbol", "Direction", "Rule", "Threshold price",
        "Percentage points", "Active", "Triggered", "Triggered at",
        "Requested quantity", "Sold quantity", "Recorded sale prices",
    ]
    rows = []
    for label, bt, study, engine, run in require_runs(backtests):
        for trade in run.trades:
            for name, rules, price_attribute in (
                ("Stop loss", trade.stop_losses, "stop_loss_price"),
                ("Take profit", trade.take_profits, "take_profit_price"),
            ):
                for rule in rules or ():
                    rows.append([
                        bt.algorithm_id, study, engine, label, run.window_role,
                        trade.id, trade.target_symbol,
                        "Short" if trade.is_short else "Long", name,
                        getattr(rule, price_attribute), rule.percentage,
                        rule.active, rule.triggered, rule.triggered_at,
                        rule.sell_amount, rule.sold_amount, rule.sell_prices,
                    ])
    return _table(columns, rows, title, theme=theme)


backtest_table = create_metrics_table
