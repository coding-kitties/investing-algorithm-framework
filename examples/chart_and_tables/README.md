# Standalone charts and tables

## Executed real-data notebook

Open [demo.ipynb](./demo.ipynb), select the project's `.venv` kernel, and run
the cells from top to bottom. Saved outputs are included. The notebook:

- Imports all three trend-following `ConfluenceScoringStrategy` examples.
  The EMA crossover evaluates 20/50-bar EMAs on two-hour candles with 20%
  position sizing.
- Downloads and caches real Bitvavo BTC/EUR candles, including indicator warmup.
- Runs nine vector backtests: three strategies across 2025 H1, 2025 H2, and 2026 H1,
  using independent EUR 10,000 portfolios, 0.25% fees per fill, and train-only
  in-sample windows. A Finterion table summarizes the nine completed runs.
- Shows 24 chart/table outputs, all built from `BacktestIndex` objects.
  The [equity and drawdown dashboard](./output/notebook/half_years/equity_drawdown_by_window.html)
  uses a window selector to switch between equity-vs-BTC charts with red
  drawdown areas.
- Time-based charts open with the full selected date range visible. You can
  still zoom in and pan.
- The returns section saves one calendar heatmap per window, with the
  strategies stacked as rows. The `Year` column compounds all twelve
  monthly returns only when they come from the same run.
  Detailed views use explicit selections; candle views also receive OHLCV.
- Runs five seeded OHLCV permutation backtests and charts their persisted
  results through the same index. Five samples demonstrate the view, not
  statistical significance.

The first execution requires Bitvavo's public API; subsequent runs reuse
the raw CSVs under `output/notebook/half_years/data/`. Backtest bundles and the
saved index are under `output/notebook/half_years/backtests/`. These generated
files are ignored.
The notebook works with the pinned **Finterion Charts 1.8.0**. An optional
notebook-only local **1.9.0** build enables a 240-pixel minimum heatmap row
label width. The notebook itself never installs or upgrades packages.

The notebook shows raw coverage and any missing Bitvavo timestamps in Finterion tables and
keeps the raw data unchanged for candle charts. Backtest inputs explicitly use
the framework's `fill_missing_timeseries_data` helper, which duplicates the preceding
**entire OHLCV row, including volume**, rather than creating flat,
zero-volume candles. Assertions verify a complete input grid and unchanged
observed rows. Filled prices are assumptions, not real quotes. This explicit
preparation is necessary because local providers do not apply the run
configuration's gap-filling flag.

## Offline gallery

The gallery demonstrates every standalone view using **finterion-charts
1.8.0**, pinned in the framework dependencies. It runs without a server,
credentials, market-data downloads, or a newer chart library.

From the repository root:

```bash
python -m examples.chart_and_tables.demo
# Headless:
python -m examples.chart_and_tables.demo --no-browser
```

Open `output/gallery.html`. The default inputs are **illustrative records**,
not the results of a trading strategy or evidence of profitability. Portfolio,
trade and stored permutation examples are intentionally synthetic. Metrics
are calculated with the framework's metric helpers. Generated bundles and
the HTML remain under the ignored `output/` directory.

For real data, reuse an existing index and optionally supply your own candles:

```bash
python -m examples.chart_and_tables.demo \
  --index /path/to/backtests \
  --ohlcv /path/to/prices.csv --symbol BTC --no-browser
```

The candle CSV needs `Datetime,Open,High,Low,Close,Volume`; `EMA20` is an
optional overlay. Timestamps are interpreted as UTC. Omit the CSV for views
that need only recorded backtest data. Missing histories or Monte Carlo
results produce an explicit **Unavailable** explanation in the gallery;
standalone helpers raise `ValueError`. Invalid inputs are never replaced
with invented trades or simulated results.

## Explore without rebuilding

- Multi-select strategies to filter layered equity, drawdown, risk, return
  charts, correlations, and tables together.
- Use the single-run selector for calendar returns, candles, portfolio,
  window timeline, asset correlation, and stored Monte Carlo distributions.
- Enable **Only the drill-down run** to narrow trading/run tables too.
- Choose a table sort column/direction. Missing values stay last. Search and
  column filtering are supplied by Finterion's table renderer.
- Hiding a legend line does **not** change the selected strategies.

The HTML contains both the renderer and all selected data. After generation
it makes no network requests. Large collections should be filtered before
building the gallery; detailed gallery views deliberately load histories.

## Python and notebooks

Every standalone chart builder accepts a keyword-only `theme=`. Use `"light"`
(`"finterion-light"`), `"dark"` (`"finterion-dark"`), or `"terminal"`
(`"terminal-dark"`), or pass a native Finterion theme name or `Theme` member,
such as `Theme.tradingview_dark`. Omitting the option preserves each builder's
default. Set `FINTERION_CHARTS_THEME` in the notebook's setup cell to apply one
theme to all notebook charts, including the charts inside grids.

```python
from investing_algorithm_framework import (
    BacktestIndex, BacktestDateRange,
    equity_chart, equity_drawdown_chart, drawdown_chart, backtest_table,
    create_trades_table,
)

index = BacktestIndex.open("/path/to/backtests")
selected = index.filter(lambda row: row["engine_type"] == "event")

daterange = BacktestDateRange("2025-01-01", "2025-12-31")
equity_chart(selected, daterange).save("equity.html")
equity_drawdown_chart(selected, daterange).save("equity-and-drawdown.html")
drawdown = drawdown_chart(selected)
drawdown.save("drawdown.html")       # self-contained, no IPython needed
drawdown.display_in_jupyter()       # use as the final notebook expression

table = backtest_table(selected)     # summary by default; level="run" for runs
table.sort_by("Profit Factor", descending=True).display_in_jupyter()

detail = selected.filter(
    lambda row: row["algorithm_id"] == "my-strategy",
    study="my-study", window=0,
)
create_trades_table(detail).display_in_jupyter()
backtest_table(detail).display_in_jupyter()
```

`study=` filters index rows without opening bundles. `window=` accepts a
`BacktestWindow`, a window name, or a zero-based run position within each
study and engine. It loads the matching bundles and rebuilds summary rows
from only the selected runs' recorded metrics. Use `level="run"` to display
the recorded per-run metrics directly. A predicate in the same call sees the
recomputed window metrics. To narrow candidates before opening bundles,
chain a row filter first, then call `.filter(window=...)`. The original index
and bundles are unchanged.

Each chart has its own module under `investing_algorithm_framework.analysis.charts`.
The general table implementation is `investing_algorithm_framework.analysis.tables.table`.
Both package-level and direct-module imports are supported:

```python
from investing_algorithm_framework.analysis.charts import equity_drawdown_chart
from investing_algorithm_framework.analysis.charts.equity_chart import equity_chart
from investing_algorithm_framework.analysis.tables.table import backtest_table
```

Existing `create_*` imports remain compatible. Short chart names such as
`returns_chart` and `rolling_risk_chart` are also available at the framework root.

Equity charts and return heatmaps accept `benchmarks=[{"btc": close_prices}]`
and optional `benchmark_labels=[{"btc": "BTC/EUR"}]`. Prices are pandas Series
with a DatetimeIndex. Equity normalizes each benchmark separately and still
accepts the older `benchmark`/`benchmark_label` pair. Monthly, yearly, and
generic return heatmaps show benchmark rows; the calendar heatmap shows a
separate panel per benchmark. Returns use the last quote at or before each
period boundary, with the first and last periods clipped to the selected
window or run. A period without an opening quote or a newer quote stays blank.
Benchmark returns exclude trading costs and are not annualized.

Use `title="My table"` to change a table's title and `theme=` to match a chart's
theme. The notebook uses the same theme setting for both. In the updated local
Finterion renderer, click a column heading to sort, and click it again to reverse
the order. Short notebook tables use a compact viewport.
Pass `strategy_labels=True` to the equity or combined equity/drawdown chart
to show strategy IDs without the run details when the IDs are unique.
Pass `height=720` to `equity_drawdown_chart` for a 720-pixel minimum chart
height. When displaying the result directly in Jupyter, use
`.display_in_jupyter(height=720)` to size the iframe to match.
The combined equity/drawdown chart clips both panels to the same date range,
but calculates drawdown against the full-history peak, not a reset peak at
the start of the view for strategies. Benchmark drawdowns use the running
peak of the displayed benchmark curve within each window.

`demo.build_views(index, prices)` returns the gallery data.
`demo.gallery_html(data)` returns its self-contained HTML; in a notebook:

```python
from html import escape
from IPython.display import HTML, display
from examples.chart_and_tables.demo import build_views, gallery_html

html = gallery_html(build_views(index))
display(HTML(
    '<iframe sandbox="allow-scripts" style="width:100%;height:1000px;border:0" '
    'srcdoc="' + escape(html, quote=True) + '"></iframe>'
))
```

## View reference

Every helper accepts `BacktestIndex`, `Backtest`, or an iterable of backtests.
Pass the filtered index to charts and tables, or pass the `Backtest` objects
you want to plot directly. Individual charts require exactly one run.
Index study/engine/universe filters are retained when a bundle is opened.

| Helper | Additional input / options |
| --- | --- |
| `equity_chart` | Alias of `create_layered_equity_chart` |
| `equity_drawdown_chart` | Required `BacktestDateRange`; equity and full-history drawdown in linked panels; same equity/benchmark options |
| `equity_drawdowns` | Map each window name to `(backtests, daterange)`. The default dropdown shows one window at a time; `layout="stack"` shows all windows in one column with checkboxes instead. `height` sizes the notebook canvas; `chart_height` sizes each stacked chart (default 720 px). Standalone HTML fills the browser viewport. |
| `drawdown_chart` | Alias of `create_drawdown_chart` |
| `backtest_table` | Alias of `create_metrics_table`. Takes `study=`, `engine=`, and `window=` with a `BacktestIndex`. The default summary shows common metrics and prefers one aggregate row per strategy, study, and engine. A window defaults to the recorded per-run metrics. Use `metrics=` for diagnostics and `precision=` to round numeric values. `benchmarks=` and `benchmark_labels=` add buy-and-hold comparisons over the selected windows, without trade metrics. |
| `create_layered_equity_chart` | Required `BacktestDateRange`; normalized/absolute equity; optional timestamp-indexed benchmark |
| `create_drawdown_chart` | Recorded drawdowns or full-equity high-water marks |
| `create_returns_chart` | `period="monthly"` or `"yearly"`; `kind="heatmap"` compares recorded returns across runs, leaving missing periods blank. A yearly value may cover only part of a year. |
| `monthly_return_heatmap` (alias `monthly_returns_heatmap`) | Same window mapping and layout options as `equity_drawdowns`. Each calendar year shows Jan–Dec and a compounded total for the covered months. Partial years are labeled and not annualized; the total stays blank if a covered month is missing for that run. The notebook exports `monthly_returns_heatmap.html`. |
| `yearly_return_heatmap` (alias `yearly_returns_heatmap`) | Same window mapping and layout options as `equity_drawdowns`. Partial returns are labeled in their cells with the local renderer, or on the year header with Finterion Charts 1.8. The notebook exports `yearly_returns_heatmap.html`. |
| `create_calendar_returns_chart` | One run; missing calendar months stay null |
| `create_return_distribution_chart` | Daily return histograms; explicit `bins`; `layout="grid"` returns a selectable `ChartCanvas` with one histogram per run. `chart_height` sizes each grid chart (default 320 px), or sets the minimum height of the single stacked chart. Use `run_label(strategy_id, run)` as a callback to customize labels; they must be unique. |
| `create_rolling_risk_chart` | `metric="sharpe"`, `"sortino"`, `"volatility"`; explicit daily `window`, annualization and risk-free rate |
| `create_price_chart` | OHLCV DataFrame, `symbol`, optional indicator column names |
| `create_portfolio_chart` | `view="cash"`, `"allocation"`, `"exposure"`, `"contribution"` |
| `create_correlation_chart` | Pairwise daily return correlations; explicit minimum common observations |
| `create_window_chart` | Reference close DataFrame; train/test timeline |
| `create_window_correlation_chart` | Symbol-to-OHLCV mapping for one selected run's asset correlations |
| `create_window_comparison_chart` | Recorded per-window scalar metric |
| `create_monte_carlo_chart` | Stored permutation results; explicit `metric` and `bins` |
| `create_metrics_table` | `level="summary"` or `"run"`; metric names; optional precomputed benchmark metrics |
| `create_trades_table` | Direction, status, quantities, fees, recorded net gain |
| `create_orders_table` | Submitted quantity vs cumulative filled quantity, status and fees |
| `create_protective_rules_table` | Stop-loss/take-profit thresholds, triggers and recorded sales |
| `create_study_results_table` | Study/engine/window, train/test ranges and run role |
| `create_window_coverage_table` | Summary evaluated/expected window counts |

Charts return `ChartSpec`; tables return a `TableSpec`-compatible object with
nonmutating `sort_by(column, descending=False)`. All support offline notebook
display. Tables can be included in HTML with the shared report renderer:

```python
from pathlib import Path
from investing_algorithm_framework.app.reporting.charts._finterion_render import render_chart_html

Path("trades.html").write_text(
    "<!doctype html>" + render_chart_html(
        create_trades_table(selected).to_dict()
    ),
    encoding="utf-8",
)
```

## Units and missing data

- Chart returns/drawdowns/volatility use fractions; calendar and periodic bars
  format them as percentages. Table percentage columns use percentage points.
- Benchmark quotes use their availability timestamps and past quotes only.
  Equity normalization is account-value growth, not cash-flow-adjusted alpha.
- Daily return/risk views reuse cash-flow-adjusted snapshot returns when
  available. Equity-only runs use account-value returns. Missing days, warmup
  and undefined risk ratios remain gaps, never zero or forward-filled returns.
- Tables retain numeric metrics for sorting and show **Unavailable** for
  missing values. A legitimate infinite profit factor is labeled **Infinity**.
- Summary tables and window-count tables read index rows without opening
  bundles, equity or trade histories.
- Recorded `statistic_coverage` from #661 is exposed as cell annotations and in
  Markdown/MCP/report coverage explanations. **1.50 (1 of 2 windows)** is
  different from an intentionally single-window value of **1.50**. Unavailable
  metrics retain the recorded reason. Old results without coverage metadata
  are not assigned an invented denominator; this branch does not implement
  or merge #661's aggregation changes.
- Allocation/exposure are **cost-based**, not per-symbol market value.
  Contribution is closed-trade net gain in quote currency. Noncash portfolio
  value includes pending value. Compare compatible quote currencies.
- Orders contain cumulative fill state, not an execution-by-execution ledger.
  The candle view marks the recorded filled state at its update timestamp.
  Threshold-trigger markers are not claimed to be execution prices.

## Restricted-network local setup

Use the provided 1.8 checkout, not a latest-version install. With its build
backend (`hatchling`) already installed:

```bash
python -m pip install --no-index --no-deps --no-build-isolation \
  /path/to/finterion-charts/bindings/python
```

Alternatively, run against its source without installing anything:

```bash
PYTHONPATH=/path/to/finterion-charts/bindings/python/src \
  python -m examples.chart_and_tables.demo --no-browser
```

Keep the existing framework dependencies installed. No command above resolves
or downloads a newer chart release.

To try the wider heatmap labels with a local 1.9.0 checkout that includes
`row_label_width` and its rebuilt embed bundle, install it into the notebook's
ignored directory instead of replacing the project's pinned package:

```bash
python -m pip install --no-index --no-deps --no-build-isolation --upgrade \
  --target examples/chart_and_tables/output/notebook/finterion-1.9 \
  /path/to/finterion-charts/bindings/python
```

Run this from the repository root with the project's Python, then restart
the notebook kernel. Without the local build, the notebook uses 1.8.0 and
leaves the row label width at the renderer's default.
