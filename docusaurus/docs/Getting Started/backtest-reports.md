---
sidebar_position: 10
---

# Backtest Reports

`BacktestReport` turns persisted backtest results into an interactive HTML
dashboard. Use it to compare studies and engines, inspect individual windows,
review trades and risk, and record research decisions. Reports work with one
backtest, many algorithms, and `.obtf` bundles containing multiple studies or
both execution engines.

:::tip Working with hundreds or thousands of backtests?
A `BacktestReport` inlines every backtest into a single HTML file, which becomes too heavy for a browser past a few dozen backtests. Use the [Backtest Storage Layer](./backtest-storage.md) to filter your collection down (in SQLite, sub-100 ms) and render reports only over the winners.
:::

## Quick Start

```python
from investing_algorithm_framework import BacktestReport

# Single strategy report
report = BacktestReport(backtests=[backtest])
report.show()  # Opens a browser, or renders inline in Jupyter.
```

## Creating Reports

### Standalone layered equity chart

Use `create_layered_equity_chart(backtests, daterange)` to compare equity
without constructing a full report or reshaping metrics manually:

```python
from investing_algorithm_framework import (
    BacktestDateRange, create_layered_equity_chart,
)

chart = create_layered_equity_chart(
    backtests=results,  # BacktestIndex, a Backtest, or an iterable of Backtests
    daterange=BacktestDateRange("2024-01-01", "2024-12-31"),
)
chart.display_in_jupyter()  # Offline notebook display; requires notebook extras.
chart.save("equity.html")  # Self-contained offline HTML with Finterion 1.8.
```

Every overlapping run across all studies and both engines gets a labeled line
in the same panel. The inclusive date range clips observations, and each line
is normalized to 1 at its first selected point. Missing observations remain
gaps; curves are not interpolated, combined, or extended past their history.
This is normalized portfolio equity, not cash-flow-adjusted return.
Normalization uses a linear axis, not a logarithmic scale. To display original
portfolio balances instead, pass `normalize=False`:

```python
chart = create_layered_equity_chart(results, daterange, normalize=False)
chart.display_in_jupyter()
```

Absolute values retain each run's quote currency, so compare runs using the
same currency. Zero or negative starting values are allowed in absolute mode;
normalization requires a positive first selected value.

Add a benchmark curve by supplying a pandas Series with a DatetimeIndex of
quote-availability timestamps:

```python
chart = create_layered_equity_chart(
    results, daterange, normalize=True,
    benchmark=benchmark_prices, benchmark_label="S&P 500 (^GSPC)",
)
chart.display_in_jupyter()
```

The benchmark is normalized to its first available sampled quote. A supplied
quote before the date range can establish its starting reference. The most
recent available quote is carried forward at each chart timestamp, including
weekends and holidays; future quotes are never filled backward. If no starting
quote is available, the benchmark starts later with a gap. Benchmark overlays
require normalized mode, avoiding mixing index points with currency balances.
The chart helper itself does not fetch data.

The runnable example downloads the S&P 500 **price index** (`^GSPC`) using
`download_v2` with the optional Yahoo integration:

```bash
poetry install --extras yahoo
python -m examples.charts.layered_equity_chart --sp500
```

In Python, use `main(sp500=True)`. Downloading needs
internet access, but the HTML chart remains self-contained. This price-index
comparison excludes dividends and does not convert USD returns to EUR.

An index loads its referenced bundles one at a time; filter it first to limit
the algorithms loaded. Index study, engine and universe filters are respected;
use `BacktestIndex.filter(study=..., window=...)` to narrow the runs before
passing the index to a chart or table. Runs use stored
equity metrics, or portfolio snapshots if those
metrics are absent. Missing selected data and invalid normalization baselines
raise explicit errors rather than silently dropping a curve.
Identical repeated observations (such as opening snapshots) are collapsed;
conflicting equity values at the same timestamp are rejected.
The shared vertical range includes all selected curves, so comparison lines
are not clipped to the primary curve's values.

### Standalone charts and tables gallery

The framework pins **finterion-charts 1.8.0**. Run the offline gallery:

```bash
python -m examples.chart_and_tables.demo --no-browser
```

Open `examples/chart_and_tables/output/gallery.html`. It includes equity and
benchmark overlays, drawdown, monthly/yearly/calendar returns, distributions,
rolling Sharpe/Sortino/volatility, candles and trading activity, portfolio
views, correlations, windows and stored Monte Carlo distributions. Tables cover
summary/run metrics, trades, orders vs fills, protective rules, studies and
window coverage. Shared strategy selection is separate from legend visibility;
single-run drill-down and table sorting work without rebuilding the gallery.

Default data is explicitly illustrative, with no network or market-data
downloads. To use actual results, pass `--index /path/to/backtests` and,
optionally, `--ohlcv /path/to/prices.csv --symbol BTC`. See the
[gallery README](https://github.com/coding-kitties/investing-algorithm-framework/tree/main/examples/chart_and_tables)
for every API, notebook examples, units, missing-data behavior and local-library
installation without downloading a newer release.

```python
from investing_algorithm_framework import (
    equity_chart, equity_drawdown_chart, drawdown_chart,
    backtest_table, create_trades_table,
)

equity_chart(results, daterange).save("equity.html")
equity_drawdown_chart(results, daterange).save("equity-and-drawdown.html")
drawdown_chart(results).save("drawdown.html")
backtest_table(results).sort_by(
    "Profit Factor", descending=True,
).display_in_jupyter()
# Here, results is a BacktestIndex.
detail = results.filter(
    algorithm_id="my-strategy",
    engine="event",
    study="my-study",
    window=0,
)
create_trades_table(detail).display_in_jupyter()
```

To select a named window, use `window_name` instead of `window`.
`window_part` filters recorded runs by their train or test role. Omit it
to keep both. The result is a new index with recalculated summaries.

```python
from investing_algorithm_framework import WindowPart, create_equity_chart

training = results.filter(
    engine="vector",
    study="my-study",
    algorithm_id="my-strategy",
    window_name="2025 H1",
    window_part=WindowPart.TRAIN,
)
backtest = training.first()
if backtest is not None:
    chart = create_equity_chart(backtest=backtest, chart_height=700)
    chart.show()
```

`first()` returns `None` for an empty index. To compare strategies, pass
the filtered index directly instead of calling `first()`. Both builders
accept a backtest, an iterable of backtests, or an index.

```python
from investing_algorithm_framework import create_equity_drawdown_chart

selection = results.filter(
    engine="vector", study="my-study", window_part=WindowPart.TRAIN,
)
chart = create_equity_chart(
    backtests=selection, title="Equity", window_name="2025 H1",
    chart_height=400,
)
canvas = create_equity_drawdown_chart(
    backtests=selection, title="Equity and drawdown",
    layout="stack", chart_height=400, height=1200,
)
```

One matching window produces a standalone chart with all selected strategies
overlaid, even if the index already narrowed the selection. Multiple windows
produce a canvas with a dropdown by default (`layout="single"`) or one chart
per row (`layout="stack"`). `chart_height` sizes a standalone chart or each
stacked chart; `height` sizes the notebook canvas. Equity and benchmarks
start at 1 independently in each window.

To overlay a price series, pass `benchmarks=[{"btc": close}]` and
`benchmark_labels=[{"btc": "BTC/EUR"}]`, where `close` is a pandas Series
with a DatetimeIndex.

For drawdowns alone, `create_drawdown_chart` overlays the selected runs on
one timeline. Each benchmark uses the latest quote available at each chart
timestamp. Missing prices before the first quote remain gaps.

```python
from investing_algorithm_framework import create_drawdown_chart

chart = create_drawdown_chart(
    backtests=selection, title="Drawdown Chart", window_name="2025 H1",
    benchmarks=[{"btc": close}], benchmark_labels=[{"btc": "BTC/EUR"}],
    chart_height=400,
)
```

### Return charts

All five return charts reserve 32 pixels for each panel title within the
chart height. Use the same selection options across the five views. Pass a filtered index
to compare strategies. The calendar shows one panel per run and shares
benchmark panels across runs with the same start and end dates.
Total, calendar, monthly and yearly returns use strategy IDs for legends,
panel titles and heatmap rows. Ambiguous IDs retain the full run label.
Pass `strategy_labels=False` to always show full run labels.

```python
from investing_algorithm_framework import (
   WindowPart, create_total_returns_chart, create_calendar_returns_chart,
   create_monthly_returns_chart, create_yearly_returns_chart,
   create_return_distribution_chart,
)

options = dict(
   backtests=results.filter(study="my-study", algorithm_id="my-strategy"),
   engine="vector", window_name="2025 H1", window_part=WindowPart.TRAIN,
   chart_height=400, theme="terminal",
)
total = create_total_returns_chart(title="Total returns", **options)
calendar = create_calendar_returns_chart(**options)
monthly = create_monthly_returns_chart(**options)
yearly = create_yearly_returns_chart(kind="bar", **options)
distribution = create_return_distribution_chart(bins=30, **options)
```

The total returns line uses recorded cumulative returns or, if unavailable,
equity divided by starting equity minus one. A value of `0.10` means +10%.
The calendar groups months by year. Monthly and yearly comparisons default
to heatmaps; use `kind="bar"` for bars. A partial year's return covers only
the recorded period. The distribution is a histogram of daily returns.

Omit `window_name` from both the index filter and the chart builder to
compare windows using a dropdown. All five return charts and standalone
drawdown group strategies and benchmarks by window. A single matching
window produces a standalone chart. The distribution chart's explicit
`layout="grid"` keeps its run checkboxes instead of a window dropdown.

Pass `benchmarks=[{"btc": close}]` and `benchmark_labels=[{"btc": "BTC/EUR"}]`
to compare daily returns in either stacked or grid layout. Strategies with
the same date range share a benchmark histogram. Only consecutive UTC days
with observed closing prices contribute returns.

### Rolling risk and backtest windows

Use `window_name` to select a backtest window.
Rolling charts and asset correlations show a dropdown when multiple
windows match. The timeline and comparison keep all windows visible.

```python
from investing_algorithm_framework import (
    create_rolling_sharpe_chart, create_rolling_risk_chart,
    create_rolling_sortino_chart, create_rolling_volatility_chart,
    create_backtest_window_chart, create_window_comparison_chart,
    create_window_correlation_chart,
)

sharpe = create_rolling_sharpe_chart(selection)
sortino = create_rolling_sortino_chart(selection)
volatility = create_rolling_volatility_chart(selection)
risk = create_rolling_risk_chart(
    selection, metric="all", chart_height=800, height=1000,
)
timeline = create_backtest_window_chart(selection, reference=prices)
comparison = create_window_comparison_chart(selection, metric="sharpe_ratio")
correlation = create_window_correlation_chart(
    selection, assets_data={"BTC": prices, "ETH": eth_prices},
)
```

Supply price DataFrames with a datetime index and a `Close` column.
Correlation compares asset returns, not strategy returns. Rolling risk
shows Sharpe, Sortino and annualized volatility together with `metric="all"`.
For rolling charts, `height` sizes the multi-window notebook canvas in
pixels. `chart_height` sets the minimum height of each chart, including
standalone charts.
All rolling charts read recorded `.obtf` histories only. Backtests use
up to 365 daily returns, require at least 30 observations and annualize
on a 365-day basis. Warmup periods and undefined ratios appear as gaps.
If a selected run lacks a requested history, the chart raises `ValueError`.
Older bundles with only rolling Sharpe still support the Sharpe chart.
Regenerate them with the default metrics for the combined view.

Chart builders live under `investing_algorithm_framework.analysis.charts`;
tables share `investing_algorithm_framework.analysis.tables.table`. Imports from
these packages/modules and the framework root are supported. Existing `create_*`
names remain compatible. `backtest_table` defaults to summary metrics; pass
`level="run"` for individual runs. The combined equity/drawdown view keeps
full-history drawdown peaks even when its date range starts later.

All standalone views accept `BacktestIndex`; summary-only tables do not load
bundles or detailed histories. Missing chart observations remain gaps and
missing table metrics are Unavailable, never fabricated zeroes. Recorded
per-statistic coverage is attached to table cells and explained in summary
Markdown/MCP/HTML output. Old results without that metadata are not assigned an
invented denominator. Portfolio allocation/exposure use recorded **cost**;
contribution uses realized net gain, not invented market-value attribution.

### Dedicated dashboard demo

The [dashboard demo](https://github.com/coding-kitties/investing-algorithm-framework/tree/main/examples/dashboard_demo)
runs a declarative confluence strategy on deterministic local OHLCV data through
both vector and event backtesting. It saves and reopens the results,
then generates individual dashboards and a side-by-side comparison without
exchange credentials or data downloads.

From the repository root:

```bash
python -m examples.dashboard_demo.demo
```

The demo automatically opens `examples/dashboard_demo/output/comparison.html`
in your default browser; use `--no-browser` for headless runs.
To regenerate the HTML
after reporting changes without rerunning backtests:

```bash
python -m examples.dashboard_demo.demo --reports-only
```

### From a Backtest Object

`run_backtest()` returns a `BacktestIndex`. Load the selected bundle before
passing it to `BacktestReport`:

```python
from investing_algorithm_framework import Study, Universe, BacktestWindow

study = Study(
    universe=Universe(market="bitvavo", trading_symbol="EUR"),
    initial_capital=1000,
    backtest_windows=[BacktestWindow(train_range=backtest_range)],
)

results = app.run_backtest(strategy=strategy, study=study)
backtest = next(results.iter_backtests())

report = BacktestReport(backtest)
report.show(browser=True)
```

`BacktestReport(backtest)` remains supported for compatibility. New code should
prefer the explicit `backtests=[...]` form.

### From Multiple Backtests

Compare strategies side by side in a single dashboard:

```python
results = app.run_backtests(strategies=strategies, study=study)
selected = results.filter(
    lambda row: row["summary.sharpe_ratio"] > 1.0
)
backtests = selected.load_backtests(workers=1)

report = BacktestReport(backtests=backtests)
report.show()
```

Filtering the lightweight index before loading bundles keeps report generation
bounded to the strategies you actually want to compare.

This generates a multi-strategy comparison dashboard with:

- sortable performance and trading-activity tables;
- normalized equity and drawdown overlays;
- return scenarios, distributions, rolling Sharpe, and correlations;
- per-strategy runs, monthly and yearly returns, trades, orders, and positions;
- a window selector for comparing equivalent historical periods.

### Select a study

By default, the report expands every populated `(study, engine)` pair into a
separate dashboard entry. This lets a single `.obtf` bundle compare in-sample
and out-of-sample studies or vector and event evidence side by side.
Vector and event results for the same algorithm are labelled by engine even
when loaded from separate bundles.

Trade, order, and rejected-signal timestamps retain their intraday times and
timezone offsets in tables and timelines. Trade durations are displayed from
their hour-based values, and the yearly totals in monthly-return views compound
the available monthly returns rather than summing them.
Equity correlations align the displayed curves by shared dates, not by sample
index, so differently sampled vector and event results can be compared.

Scope an in-memory report to one named study when needed:

```python
report = BacktestReport(
    backtests=results.load_backtests(workers=1),
    study="walk_forward_validation",
)
```

### From Saved Backtests on Disk

Load previously saved backtests from a directory:

```python
report = BacktestReport.open(directory_path="./my_backtests")
report.show()
```

The `open()` method recursively finds supported saved backtests, including
`.obtf` bundle files, and loads them into one report.

:::tip Open Backtest Format
Backtests are saved by default as `.obtf` bundles. A bundle preserves studies,
universes, windows, engine results, orders, trades, metrics, and lineage needed
by reports and downstream analysis.

For larger selected sets, opt into parallel loading:

```python
report = BacktestReport.open(directory_path="./my_backtests", workers=4)
```
:::

You can also combine disk and in-memory backtests:

```python
report = BacktestReport.open(
    backtests=[my_new_backtest],
    directory_path="./saved_backtests"
)
report.show()
```

## Recalculating Metrics

When metric calculations are updated in a newer framework version, previously saved backtests may have stale metrics. Use `recalculate_backtests_in_directory` to recompute all per-run and summary metrics from the raw portfolio snapshots and trades — **directly on disk**, without ever loading the full set of backtests into memory:

```python
from investing_algorithm_framework import recalculate_backtests_in_directory

# Rewrites every bundle in ./my_backtests in place
recalculate_backtests_in_directory("./my_backtests")
```

Each backtest is loaded, recalculated, and written back **inside a worker process**, so the parent process's memory footprint stays flat regardless of how many backtests are processed. This is the recommended approach for any non-trivial batch (hundreds to thousands of backtests with portfolio snapshots and trades can otherwise consume tens of GB).

Write to a different directory instead of in place:

```python
recalculate_backtests_in_directory(
    src_dir="./my_backtests",
    dst_dir="./my_backtests_v2",
)
```

Use a custom risk-free rate (otherwise each backtest's stored rate is used):

```python
recalculate_backtests_in_directory("./my_backtests", risk_free_rate=0.04)
```

Limit which metrics are recomputed, or tune parallelism:

```python
recalculate_backtests_in_directory(
    "./my_backtests",
    metrics=["cagr", "sharpe_ratio", "max_drawdown", "win_rate"],
    workers=4,
    show_progress=True,
)
```

For each backtest, the function:
1. Recomputes per-run `BacktestMetrics` from raw `portfolio_snapshots` and `trades`
2. Regenerates `BacktestSummaryMetrics` by aggregating the updated per-run metrics
3. Writes the updated bundle back to disk and (by default) refreshes `index.parquet`

:::warning Deprecated: `recalculate_backtests(List[Backtest])`
The in-memory variant `recalculate_backtests(backtests)` is **deprecated since 8.7.2** and will be removed in a future major release. Holding many backtests in the parent process is memory-unsafe — each `Backtest` carries portfolio snapshots, trades and timeseries, so a list of a few thousand backtests can easily consume tens of GB before any work starts. Use `recalculate_backtests_in_directory(src_dir, ...)` instead.
:::

## Saving Reports

Save the report as a standalone HTML file you can share or open later:

```python
report = BacktestReport(backtests=[backtest_a, backtest_b])
report.save("strategy_comparison.html")
```

The output is a single `.html` file with the report CSS, JavaScript, and
backtest data embedded. Core analysis works without a report server. Connecting
to Finterion from its optional marketplace panel requires internet access and
loads the Finterion authentication SDK.

## Viewing in Jupyter

`show()` automatically detects Jupyter notebooks and renders the dashboard inline:

```python
# In a Jupyter notebook cell:
report = BacktestReport.open(directory_path="./backtests")
report.show()           # Renders inline in the notebook
report.show(browser=True)  # Also opens in the browser
```

## Dashboard Features

The layout adapts to the number of populated study-engine views.

### Single view

A report containing one study and engine uses four tabs:

| Tab | Contents |
| --- | --- |
| **Overview** | Headline KPIs, equity and drawdown, window coverage, and run selection. |
| **Performance** | Monthly/yearly returns, return distribution, rolling Sharpe, and calendar analysis. |
| **Trades** | Trades, orders, positions, activity, and signal rejection details. |
| **Risk** | Drawdown, exposure, risk metrics, and time-weighted views where available. |

### Comparison view

Loading multiple algorithms, studies, or engines enables ranking and comparison.
The overview includes best-result KPIs, a strategy-by-window coverage matrix,
sortable key-metric and trading-activity tables, return scenarios, and
normalized equity and drawdown overlays.

Each study-engine entry has **Summary**, **Runs**, and **Performance** tabs. The
comparison page adds:

- strategy selection and challenger highlighting;
- CAGR, Sharpe, Sortino, Calmar, drawdown, win-rate, and profit-factor charts;
- monthly returns or cumulative growth as rows or a heatmap;
- yearly returns, distributions, rolling Sharpe, and correlation matrices;
- window-specific comparisons through the sticky window selector.

### Report Builder and research notes

The Report Builder stores analysis notes in the report, associates strategies
with keep/maybe/reject decisions, captures chart snapshots, and exports research
context. The MCP setup panel shows how compatible AI clients can query the same
backtest directory for deeper analysis.

### Appearance and marketplace

The dashboard supports light and dark themes and responsive navigation. Its
Finterion panel explains publishing and can connect to the marketplace when the
viewer is online.

## Example: Full Workflow

```python
from investing_algorithm_framework import BacktestRunConfiguration
from datetime import datetime, timezone
from investing_algorithm_framework import (
    create_app, BacktestDateRange, BacktestReport, Study, Universe,
    BacktestWindow, recalculate_backtests_in_directory,
)

app = create_app()
# ... configure strategies, market, portfolio ...

# Run backtests across multiple time periods
date_ranges = [
    BacktestDateRange(
        start_date=datetime(2022, 1, 1, tzinfo=timezone.utc),
        end_date=datetime(2022, 12, 31, tzinfo=timezone.utc),
        name="2022"
    ),
    BacktestDateRange(
        start_date=datetime(2023, 1, 1, tzinfo=timezone.utc),
        end_date=datetime(2023, 12, 31, tzinfo=timezone.utc),
        name="2023"
    ),
]

study = Study(
    universe=Universe(market="bitvavo", trading_symbol="EUR"),
    initial_capital=1000,
    backtest_windows=[BacktestWindow(train_range=dr) for dr in date_ranges],
)

app.run_backtests(
    strategies=my_strategies,
    study=study,
    run_configuration=BacktestRunConfiguration(
        backtest_storage_directory="./backtests",
    ),
)

# Optional: recalculate metrics with updated calculations (memory-safe, on disk)
recalculate_backtests_in_directory("./backtests", risk_free_rate=0.04)

# Generate and save the comparison report
report = BacktestReport.open(directory_path="./backtests")
report.save("comparison_report.html")
report.show(browser=True)
```

## API Reference

### `BacktestReport`

| Method | Description |
|--------|-------------|
| `BacktestReport(backtests=[...])` | Create a report from one or more Backtest objects |
| `BacktestReport(backtest)` | Create a report from a single Backtest (backward compatible) |
| `BacktestReport.open(directory_path=..., backtests=[...])` | Load backtests from disk and/or combine with in-memory backtests |
| `BacktestReport(backtests=[...], study="name")` | Render only one named study from in-memory bundles |
| `report.show(browser=False)` | Display the report. In Jupyter: renders inline. Otherwise: opens browser. Set `browser=True` to force browser. |
| `report.save(path)` | Save the report as a self-contained HTML file |
| `report.pretty_print()` | Print an aggregate summary of rejected signals |

### `recalculate_backtests_in_directory`

Stream-recalculates every backtest bundle on disk inside worker processes. The full `Backtest` never crosses the process boundary, so parent memory stays flat.

| Parameter | Type | Description |
|-----------|------|-------------|
| `src_dir` | `str \| Path` | Directory containing `.obtf` bundles (and/or legacy backtest directories) |
| `dst_dir` | `str \| Path`, optional | Output directory. If `None`, bundles are rewritten in place inside `src_dir` |
| `risk_free_rate` | `float`, optional | Override risk-free rate. If `None`, uses each backtest's stored rate |
| `metrics` | `List[str]`, optional | Specific metrics to compute. If `None`, computes all default metrics |
| `workers` | `int`, optional | Number of parallel worker processes. Defaults to `min(8, cpu_count)`. Pass `1` for serial |
| `show_progress` | `bool` | Display a tqdm progress bar (default `False`) |
| `include_ohlcv` | `bool` | Re-emit attached OHLCV data with the bundle (default `False`) |
| `max_tasks_per_child` | `int`, optional | Recycle each worker after this many tasks so RSS stays bounded (default `16`) |
| `update_index` | `bool` | Rewrite `index.parquet` in the destination directory (default `True`) |
| `study` | `str`, optional | Recompute only runs in the named study |
| `engine` | `str`, optional | Recompute only `"vector"` or `"event"` runs |
| `windows` | `List[BacktestDateRange]`, optional | Recompute only matching date ranges |

**Returns:** `int` — the number of backtests recalculated.

### `recalculate_backtests` *(deprecated)*

:::warning Deprecated since 8.7.2
Use [`recalculate_backtests_in_directory`](#recalculate_backtests_in_directory) instead. This in-memory variant will be removed in a future major release.
:::

| Parameter | Type | Description |
|-----------|------|-------------|
| `backtests` | `List[Backtest]` | The backtests to recalculate (mutated in place and returned) |
| `risk_free_rate` | `float`, optional | Override risk-free rate. If `None`, uses each backtest's stored rate (falls back to `0.0`) |
| `metrics` | `List[str]`, optional | Specific metrics to compute. If `None`, computes all default metrics |

**Returns:** `List[Backtest]` — the same backtest objects with updated metrics.
