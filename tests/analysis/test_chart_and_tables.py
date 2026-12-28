import json
import socket
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import pandas as pd
from finterion_charts import ChartSpec, Heatmap, Theme

from investing_algorithm_framework import (
    Backtest, BacktestDateRange, BacktestEngine, BacktestIndex, BacktestMetrics,
    BacktestRun, BacktestWindow, WindowPart,
    create_calendar_returns_chart, create_correlation_chart,
    create_drawdown_chart, create_equity_chart, create_equity_drawdown_chart,
    create_layered_equity_chart,
    create_metrics_table, create_monte_carlo_chart, create_orders_table,
    create_portfolio_chart, create_price_chart, create_protective_rules_table,
    create_return_distribution_chart, create_returns_chart,
    create_total_returns_chart, create_monthly_returns_chart,
    create_yearly_returns_chart,
    create_backtest_metrics, create_rolling_risk_chart, create_rolling_sharpe_chart,
    create_rolling_sortino_chart, create_rolling_volatility_chart,
    create_study_results_table, create_trades_table,
    create_backtest_window_chart, create_window_correlation_chart,
    create_window_chart, create_window_comparison_chart,
    create_backtest_metrics_table, BacktestReport,
    equity_chart, equity_drawdown_chart, equity_drawdowns,
    drawdown_chart, backtest_table,
    monthly_return_heatmap, monthly_returns_heatmap,
    yearly_return_heatmap, yearly_returns_heatmap,
)
from investing_algorithm_framework.analysis.charts.equity_chart import (
    equity_chart as module_equity_chart,
)
from investing_algorithm_framework.analysis.charts.equity_drawdown_chart import (
    equity_drawdown_chart as module_equity_drawdown_chart,
)
from investing_algorithm_framework.analysis.tables.table import (
    backtest_table as module_backtest_table,
)
from investing_algorithm_framework.domain import (
    BacktestMonteCarloTest, Order, PortfolioSnapshot, PositionSnapshot, Trade,
    TradeStopLoss, TradeTakeProfit,
)


START = datetime(2025, 1, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)
DATES = pd.date_range(START, periods=6, freq="D")
RANGE = BacktestDateRange(START, DATES[-1].to_pydatetime())
WINDOW = BacktestWindow(RANGE, name="first")


def make_backtest(
    name="alpha", values=(100, 110, 99, 108.9, 108.9, 120), *, window=WINDOW,
):
    snapshots = [
        PortfolioSnapshot(
            created_at=date, total_value=value, unallocated=value / 2,
            cash_flow=0, position_snapshots=[
                PositionSnapshot(symbol="BTC", amount=1, cost=25),
                PositionSnapshot(symbol="ETH", amount=-1, cost=10),
            ],
        ) for date, value in zip(DATES, values)
    ]
    metrics = BacktestMetrics(
        backtest_window=window, equity_curve=list(zip(values, DATES)),
        monthly_returns=[(.1, START), (-.2, START + timedelta(days=60))],
        yearly_returns=[(.3, START)],
        total_net_gain_percentage=.2, sharpe_ratio=1.5,
    )
    run = BacktestRun(
        backtest_window=window, backtest_metrics=metrics,
        portfolio_snapshots=snapshots,
    )
    return Backtest(name, event_runs=[run])


def run_of(backtest):
    return backtest.get_runs("event", study="default")[0]


def activity(backtest):
    run = run_of(backtest)
    buy = Order(
        "LIMIT", "BUY", 1, target_symbol="BTC", trading_symbol="USD",
        price=100, filled=1, remaining=0, order_fee=1,
        order_fee_currency="USD", status="CLOSED",
        created_at=DATES[0], updated_at=DATES[1], id="buy",
    )
    sell = Order(
        "LIMIT", "SELL", 1, target_symbol="BTC", trading_symbol="USD",
        price=110, filled=1, remaining=0, status="CLOSED",
        created_at=DATES[2], updated_at=DATES[3], id="sell",
    )
    stop = TradeStopLoss(
        trade_id="trade", percentage=5, sell_percentage=100, open_price=100,
        total_amount_trade=1, triggered=True, triggered_at=DATES[3],
        created_at=DATES[0],
    )
    take = TradeTakeProfit(
        trade_id="trade", percentage=10, sell_percentage=100, open_price=100,
        total_amount_trade=1, triggered=True, triggered_at=DATES[3],
        created_at=DATES[0],
    )
    trade = Trade(
        id="trade", orders=[buy, sell], target_symbol="BTC",
        trading_symbol="USD", opened_at=DATES[1], closed_at=DATES[3],
        open_price=100, amount=1, available_amount=0, cost=100,
        remaining=0, filled_amount=1, status="CLOSED",
        net_gain=8, total_fees=2, stop_losses=[stop], take_profits=[take],
    )
    run.orders = [buy, sell]
    run.trades = [trade]
    return run


class TestChartsAndTables(TestCase):
    def test_chart_themes_accept_aliases_and_native_themes(self):
        backtest = make_backtest()
        cases = (
            (equity_drawdown_chart, (backtest, RANGE), "dark", "finterion-dark"),
            (drawdown_chart, (backtest,), "light", "finterion-light"),
            (create_calendar_returns_chart, (backtest,), "terminal", "terminal-dark"),
            (
                create_returns_chart, (backtest,),
                Theme.tradingview_light, "tradingview-light",
            ),
            (create_returns_chart, (backtest,), "terminal-light", "terminal-light"),
        )
        for builder, args, theme, expected in cases:
            with self.subTest(builder=builder, theme=theme):
                chart = builder(*args, theme=theme)
                self.assertEqual(chart.to_dict()["display"]["theme"], expected)
        with self.assertRaisesRegex(ValueError, "invalid"):
            drawdown_chart(backtest, theme="invalid")

    def test_histogram_grid_applies_theme_to_each_chart(self):
        backtests = [make_backtest(), make_backtest("beta")]
        for options, expected in (
            ({}, "tradingview-dark"),
            ({"theme": "light"}, "finterion-light"),
        ):
            with self.subTest(options=options):
                grid = create_return_distribution_chart(
                    backtests, layout="grid", **options,
                )
                self.assertEqual(
                    [
                        chart.to_dict()["display"]["theme"]
                        for chart in grid.charts.values()
                    ],
                    [expected, expected],
                )

    def test_public_chart_and_table_entry_points_preserve_existing_behavior(self):
        backtest = make_backtest()
        backtest.regenerate_summaries()
        for build in (equity_chart, module_equity_chart):
            with self.subTest(builder=build):
                self.assertEqual(
                    build(backtest, RANGE).to_dict(),
                    create_layered_equity_chart(backtest, RANGE).to_dict(),
                )
        self.assertEqual(
            drawdown_chart(backtest).to_dict(),
            create_drawdown_chart(backtest).to_dict(),
        )
        for build in (backtest_table, module_backtest_table):
            for level in ("summary", "run"):
                with self.subTest(builder=build, level=level):
                    self.assertEqual(
                        build(backtest, level=level).to_dict(),
                        create_metrics_table(backtest, level=level).to_dict(),
                    )

    def test_equity_canvas_switches_between_independent_window_charts(self):
        windows = {
            "First": (make_backtest("alpha"), RANGE),
            "Second": (
                make_backtest("beta"),
                BacktestDateRange(DATES[2], DATES[-1]),
            ),
        }
        benchmark = pd.Series([50, 60, 75, 90, 100, 110], index=DATES)
        options = {
            "benchmark": benchmark,
            "benchmark_label": "BTC",
            "strategy_labels": True,
            "theme": "terminal-dark",
        }
        canvas = equity_drawdowns(windows, **options).to_dict()
        self.assertEqual(canvas["selector"], {"type": "dropdown", "label": "Window"})
        self.assertEqual(canvas["layout"], "single")
        self.assertFalse(canvas["layoutToggle"])
        self.assertEqual(list(canvas["charts"]), ["First", "Second"])
        stacked = equity_drawdowns(windows, layout="stack", **options).to_dict()
        self.assertEqual(stacked["layout"], "grid")
        self.assertEqual(stacked["columns"], 1)
        self.assertEqual(stacked["selected"], ["First", "Second"])
        self.assertEqual(stacked["selector"]["type"], "checkboxes")
        self.assertFalse(stacked["layoutToggle"])
        self.assertEqual(stacked["charts"], canvas["charts"])
        for name, (backtest, daterange) in windows.items():
            with self.subTest(window=name):
                self.assertEqual(
                    canvas["charts"][name],
                    equity_drawdown_chart(backtest, daterange, **options).to_dict(),
                )

    def test_equity_canvas_height_changes_only_the_notebook_viewport(self):
        windows = {"First": (make_backtest(), RANGE)}
        for layout in ("single", "stack"):
            with self.subTest(layout=layout):
                default = equity_drawdowns(windows, layout=layout)
                tall = equity_drawdowns(windows, layout=layout, height=2400)
                self.assertEqual(tall.to_dict(), default.to_dict())
                self.assertIn('height:2400px;', tall._repr_html_())
                self.assertIn(
                    'height:600px;', tall.display_in_jupyter(height=600)._repr_html_(),
                )

    def test_stacked_equity_chart_height_is_independent_of_canvas_height(self):
        windows = {"First": (make_backtest(), RANGE)}
        canvas = equity_drawdowns(
            windows, layout="stack", height=2400, chart_height=480,
        )
        self.assertEqual(canvas.to_dict()["chartHeight"], 480)
        self.assertNotIn(
            "chartMinHeight", canvas.to_dict()["charts"]["First"]["display"],
        )
        self.assertIn("height:2400px;", canvas._repr_html_())
        with self.assertRaisesRegex(ValueError, "chart_height.*stack"):
            equity_drawdowns(windows, chart_height=480)

    def test_combined_chart_clips_without_resetting_drawdown_peak(self):
        backtest = make_backtest()
        selected_range = BacktestDateRange(DATES[2], DATES[-1])
        benchmark = pd.Series([400., 420.], index=DATES[[1, 4]])
        spec = equity_drawdown_chart(
            (bt for bt in [backtest]),
            selected_range, benchmark=benchmark,
        ).to_dict()
        self.assertEqual(
            [panel["id"] for panel in spec["panels"]], ["equity", "drawdown"],
        )
        self.assertEqual(
            spec["data"]["bars"]["time"],
            (DATES[2:].as_unit("ms").asi8).tolist(),
        )
        columns = spec["data"]["columns"]
        np.testing.assert_allclose(
            columns["equity_0"], [1, 1.1, 1.1, 120 / 99],
        )
        np.testing.assert_allclose(
            columns["series_0"], [-.1, -.01, -.01, 0],
        )
        np.testing.assert_allclose(columns["benchmark"], [1, 1, 1.05, 1.05])
        self.assertNotIn("equity_1", columns)
        self.assertEqual(spec["panels"][1]["overlays"][0]["label"], "Benchmark")
        np.testing.assert_allclose(columns["series_1"], [0, 0, 0, 0])

    def test_combined_chart_accepts_a_minimum_height_in_pixels(self):
        backtest = make_backtest()
        default = equity_drawdown_chart(backtest, RANGE).to_dict()
        taller = equity_drawdown_chart(backtest, RANGE, height=720).to_dict()
        self.assertNotIn("chartMinHeight", default["display"])
        self.assertEqual(taller["display"]["chartMinHeight"], 720)
        with self.assertRaisesRegex(ValueError, "positive integer"):
            equity_drawdown_chart(backtest, RANGE, height=0)

    def test_combined_chart_aligns_recorded_drawdowns_without_interpolation(self):
        backtest = make_backtest()
        extra = DATES[2] + timedelta(hours=12)
        run_of(backtest).backtest_metrics.drawdown_series = [
            (0., DATES[0]), (-.1, extra), (0., DATES[-1]),
        ]
        spec = module_equity_drawdown_chart(
            backtest, RANGE, normalize=False,
        ).to_dict()
        columns = spec["data"]["columns"]
        self.assertEqual(
            columns["equity_0"], [100, 110, 99, None, 108.9, 108.9, 120],
        )
        self.assertEqual(
            columns["series_0"], [0, None, None, -.1, None, None, 0],
        )
        self.assertEqual(
            spec["data"]["bars"]["time"][3],
            extra.value // 1_000_000,
        )
        self.assertEqual(run_of(backtest).backtest_metrics.equity_curve[0][0], 100)

    def test_combined_chart_fills_strategy_and_benchmark_drawdowns_to_zero(self):
        spec = equity_drawdown_chart(
            [make_backtest(), make_backtest("beta")], RANGE,
            benchmark=pd.Series([400., 420.], index=DATES[[0, -1]]),
        ).to_dict()
        equity, drawdown = spec["panels"]
        self.assertEqual(equity["indicator"]["kind"], "line")
        fills = [drawdown["indicator"], *drawdown["overlays"]]
        self.assertEqual(len(fills), 3)
        self.assertEqual(len({fill["color"] for fill in fills}), 3)
        for i, fill in enumerate(fills):
            self.assertEqual(fill["kind"], "band")
            self.assertEqual(fill["lowerValues"], {"column": f"series_{i}"})
            self.assertEqual(
                spec["data"]["columns"][fill["values"]["column"]],
                [0.] * len(DATES),
            )
        self.assertIn(
            {"column": "benchmark"},
            [line["values"] for line in equity["overlays"]],
        )

    def test_combined_chart_shortens_only_unambiguous_strategy_labels(self):
        alpha = make_backtest()
        beta = make_backtest("beta")
        repeated = Backtest("alpha", event_runs=[run_of(alpha), run_of(alpha)])

        for backtest, expected in (
            (alpha, ["alpha", "beta"]),
            (repeated, ["alpha / default / event / first [1]",
                        "alpha / default / event / first [2]", "beta"]),
        ):
            spec = equity_drawdown_chart(
                [backtest, beta], RANGE, strategy_labels=True,
            ).to_dict()
            for panel in spec["panels"]:
                labels = [
                    item["label"]
                    for item in [panel["indicator"], *panel["overlays"]]
                ]
                self.assertEqual(labels, expected)

    def test_drawdown_window_with_benchmark_and_notebook_height(self):
        source = make_backtest()
        source.vector_runs = [run_of(make_backtest())]
        prices = pd.Series([100, 80, 120], index=DATES[[1, 3, 5]])
        chart = create_drawdown_chart(
            title="Drawdown Chart", backtest=source, window_name="first",
            window_part=WindowPart.TRAIN, engine="vector",
            benchmarks=[{"btc": prices}], benchmark_labels=[{"btc": "BTC"}],
            theme="terminal", chart_height=400,
        ).to_dict()
        self.assertEqual(chart["display"]["chartMinHeight"], 400)
        panel, = chart["panels"]
        self.assertEqual(panel["title"], "Drawdown Chart")
        overlay, = panel["overlays"]
        self.assertEqual(overlay["label"], "BTC")
        self.assertEqual(
            chart["data"]["columns"]["series_1"], [None, 0, 0, -.2, -.2, 0],
        )
        with self.assertRaisesRegex(ValueError, "No backtest runs"):
            create_drawdown_chart(backtest=source, window_part=WindowPart.TEST)

    def test_drawdown_uses_full_peak_and_shared_axes(self):
        first = make_backtest()
        second = make_backtest("beta", (200, 200, 100, 200, 200, 200))
        spec = create_drawdown_chart([first, second]).to_dict()
        columns = spec["data"]["columns"]
        np.testing.assert_allclose(columns["series_0"], [0, 0, -.1, -.01, -.01, 0])
        self.assertEqual(columns["series_1"], [0, 0, -.5, 0, 0, 0])
        self.assertLess(spec["panels"][0]["indicator"]["yRange"][0], -.5)
        run_of(first).backtest_metrics.drawdown_series = [
            (None, DATES[0]), (-.7, DATES[1]),
        ]
        stored = create_drawdown_chart(first).to_dict()
        self.assertEqual(stored["data"]["columns"]["series_0"], [None, -.7])
        with self.assertRaisesRegex(ValueError, "Duplicate selected run"):
            create_drawdown_chart([first, first])

    def test_total_returns_use_recorded_history_or_relative_equity(self):
        source = make_backtest()
        spec = create_total_returns_chart(
            backtest=source, benchmarks=[{"btc": pd.Series([50, 60], index=DATES[[1, 5]])}],
        ).to_dict()
        columns = spec["data"]["columns"]
        np.testing.assert_allclose(columns["series_0"], [0, .1, -.01, .089, .089, .2])
        self.assertIsNone(columns["series_1"][0])
        self.assertAlmostEqual(columns["series_1"][-1], .2)
        run_of(source).backtest_metrics.cumulative_return_series = [
            (0, DATES[0]), (-.25, DATES[-1]),
        ]
        recorded = create_total_returns_chart(source).to_dict()
        self.assertEqual(recorded["data"]["columns"]["series_0"], [0, -.25])

    def test_return_views_scope_runs_before_rendering(self):
        source = make_backtest()
        source.vector_runs = [run_of(make_backtest())]
        options = dict(
            backtest=source, engine="vector", window_name="first",
            window_part=WindowPart.TRAIN, title="Selected", chart_height=400,
        )
        for build in (
            create_total_returns_chart, create_calendar_returns_chart,
            create_monthly_returns_chart, create_yearly_returns_chart,
            create_return_distribution_chart,
        ):
            with self.subTest(builder=build.__name__):
                spec = build(**options).to_dict()
                panel, = spec["panels"]
                self.assertEqual(panel["title"], "Selected")
                self.assertEqual(spec["display"]["chartMinHeight"], 400)
                self.assertEqual(spec["display"]["titleSpace"], 32)
                with self.assertRaisesRegex(ValueError, "No backtest runs"):
                    build(backtests=[source], window_part=WindowPart.TEST)
        for build, values in (
            (create_monthly_returns_chart, [.1, None, -.2]),
            (create_yearly_returns_chart, [.3]),
        ):
            panel = build(**options).to_dict()["panels"][0]
            self.assertEqual(panel["kind"], "heatmap")
            self.assertEqual(panel["values"], [values])
            bars = build(kind="bar", **options).to_dict()["panels"][0]
            self.assertEqual(bars["values"], [v for v in values if v is not None])

    def test_returns_calendar_and_histogram_preserve_missing_periods(self):
        backtest = make_backtest()
        calendar = create_calendar_returns_chart(backtest).to_dict()["panels"][0]
        self.assertEqual(calendar["values"][0][:4], [.1, None, -.2, None])
        self.assertEqual(
            create_returns_chart(backtest).to_dict()["panels"][0]["values"],
            [.1, -.2],
        )
        self.assertEqual(
            create_returns_chart(backtest, period="yearly").to_dict()
            ["panels"][0]["values"], [.3],
        )
        histogram = create_return_distribution_chart(backtest).to_dict()
        np.testing.assert_allclose(
            histogram["panels"][0]["values"], [.1, -.1, .1, 0, 120 / 108.9 - 1],
            atol=1e-14,
        )
        with self.assertRaisesRegex(ValueError, "period"):
            create_returns_chart(backtest, period="weekly")

    def test_calendar_compares_runs_and_shares_benchmark_for_same_dates(self):
        beta = make_backtest("beta")
        run_of(beta).backtest_metrics.monthly_returns = [(0., START)]
        chart = create_calendar_returns_chart(
            backtests=[make_backtest(), beta], title="Calendar",
            engine="event", window_name="first", window_part=WindowPart.TRAIN,
            benchmarks=[{"btc": pd.Series([100, 120], index=DATES[[0, -1]])}],
            benchmark_labels=[{"btc": "Bitcoin"}], chart_height=400,
        ).to_dict()
        first, second, benchmark = chart["panels"]
        self.assertEqual("Calendar: alpha", first["title"])
        self.assertEqual("Calendar: beta", second["title"])
        self.assertEqual(first["values"][0][:3], [.1, None, -.2])
        self.assertEqual(second["values"][0][:3], [0., None, None])
        self.assertEqual(benchmark["title"], "Bitcoin: monthly returns")
        self.assertAlmostEqual(benchmark["values"][0][0], .2)

    def test_return_views_default_to_short_unambiguous_strategy_ids(self):
        sources = [make_backtest(), make_backtest("beta")]
        for build in (create_monthly_returns_chart, create_yearly_returns_chart):
            heatmap = build(sources).to_dict()["panels"][0]
            self.assertEqual(heatmap["rows"], ["alpha", "beta"])
            bars = build(sources, kind="bar", title="Returns").to_dict()
            self.assertEqual(
                [p["title"] for p in bars["panels"]],
                ["Returns: alpha", "Returns: beta"],
            )
        panel = create_total_returns_chart(sources).to_dict()["panels"][0]
        self.assertEqual(panel["indicator"]["label"], "alpha")
        self.assertEqual(panel["overlays"][0]["label"], "beta")
        sources[0].vector_runs = [run_of(make_backtest())]
        rows = create_yearly_returns_chart(sources).to_dict()["panels"][0]["rows"]
        self.assertEqual(len(set(rows)), 3)
        self.assertNotIn("alpha", rows)

    def test_daily_return_distribution_grid_preserves_run_histograms(self):
        backtests = [make_backtest(), make_backtest("beta")]
        stacked = create_return_distribution_chart(
            backtests, bins=50, chart_height=480,
        ).to_dict()
        grid = create_return_distribution_chart(
            backtests, bins=50, layout="grid", chart_height=420,
        ).to_dict()
        self.assertEqual(stacked["display"]["chartMinHeight"], 480)
        self.assertEqual(grid["chartHeight"], 420)
        self.assertEqual(grid["layout"], "grid")
        self.assertEqual(grid["columns"], 3)
        self.assertEqual(grid["selector"]["type"], "checkboxes")
        self.assertEqual(grid["selected"], list(grid["charts"]))
        self.assertEqual(len(grid["charts"]), 2)
        for chart, panel in zip(grid["charts"].values(), stacked["panels"]):
            self.assertEqual(chart["display"]["titleSpace"], 32)
            histogram, = chart["panels"]
            self.assertEqual(histogram["values"], panel["values"])
            self.assertEqual(histogram["bins"], 50)
            self.assertTrue(histogram["showMean"])

    def test_distribution_shares_benchmarks_and_skips_gaps(self):
        prices = pd.Series(
            [10, 90, 100, 110, 200, 150, 900],
            index=[START - DAY, START, START + timedelta(hours=1),
                   DATES[1], DATES[3], DATES[4], DATES[-1] + DAY],
        )
        options = dict(
            backtests=[make_backtest(), make_backtest("beta")],
            window_name="first", window_part=WindowPart.TRAIN, engine="event",
            benchmarks=[{"btc": prices}], benchmark_labels=[{"btc": "Bitcoin"}],
            title="Returns", chart_height=400,
        )
        stacked = create_return_distribution_chart(**options).to_dict()
        expected = ["alpha", "beta", "Bitcoin"]
        titles = [f"Return distribution: {label}" for label in expected]
        self.assertEqual([p["title"] for p in stacked["panels"]], titles)
        benchmark = stacked["panels"][-1]
        np.testing.assert_allclose(benchmark["values"], [.1, -.25])
        grid = create_return_distribution_chart(layout="grid", **options).to_dict()
        self.assertEqual(list(grid["charts"]), expected)
        self.assertEqual(
            [c["panels"][0]["title"] for c in grid["charts"].values()],
            titles,
        )
        self.assertEqual(grid["charts"]["Bitcoin"]["panels"][0]["values"],
                         benchmark["values"])
        with self.assertRaisesRegex(ValueError, "no finite daily returns"):
            create_return_distribution_chart(
                make_backtest(), benchmarks=[{"btc": prices.iloc[:3]}],
            )

    def test_histogram_grid_uses_custom_labels_without_losing_runs(self):
        backtests = [make_backtest(), make_backtest("beta")]
        grid = create_return_distribution_chart(
            backtests, layout="grid",
            run_label=lambda strategy_id, run: (
                f"{strategy_id} - {run.backtest_start_date:%Y}"
            ),
        ).to_dict()
        expected = ["alpha - 2025", "beta - 2025"]
        self.assertEqual(grid["selected"], expected)
        self.assertEqual(list(grid["charts"]), expected)
        self.assertEqual(
            [chart["panels"][0]["title"] for chart in grid["charts"].values()],
            expected,
        )
        with self.assertRaisesRegex(ValueError, "Duplicate histogram run label"):
            create_return_distribution_chart(
                backtests, layout="grid", run_label=lambda *_: "same",
            )

    def test_yearly_heatmap_keeps_independent_runs_and_missing_years(self):
        first = make_backtest("first")
        second = make_backtest("second")
        run_of(second).backtest_metrics.yearly_returns = [
            (0.0, START.replace(year=2027)),
        ]
        panel = create_returns_chart(
            [first, second], period="yearly", kind="heatmap",
            strategy_labels=True,
        ).to_dict()["panels"][0]
        self.assertEqual(panel["kind"], "heatmap")
        self.assertEqual(panel["rows"], ["first", "second"])
        self.assertEqual(panel["cols"], ["2025", "2026", "2027"])
        self.assertEqual(panel["values"], [[.3, None, None], [None, None, 0.]])

    def test_monthly_chart_groups_strategies_and_benchmarks_by_window(self):
        second = BacktestWindow(
            BacktestDateRange(START + 31 * DAY, START + 36 * DAY), name="Feb",
        )
        sources = [make_backtest(), make_backtest("beta")]
        for source in sources:
            run_of(source).backtest_metrics.monthly_returns = [(.1, START)]
            run = run_of(make_backtest(window=second))
            run.backtest_metrics.monthly_returns = [(-.2, START + 31 * DAY)]
            source.event_runs += [run]
        prices = pd.Series(
            [100, 150, 200, 150],
            index=[START, DATES[-1], START + 31 * DAY, START + 36 * DAY],
        )
        options = dict(benchmarks=[{"btc": prices}], chart_height=400)
        canvas = create_monthly_returns_chart(iter(sources), **options).to_dict()
        self.assertEqual(canvas["selector"], {"type": "dropdown", "label": "Window"})
        self.assertEqual(list(canvas["charts"]), ["first", "Feb"])
        for name, month, values in (
            ("first", "2025-01", [[.1], [.1], [.5]]),
            ("Feb", "2025-02", [[-.2], [-.2], [-.25]]),
        ):
            view = canvas["charts"][name]
            panel, = view["panels"]
            self.assertEqual(panel["rows"], ["alpha", "beta", "btc"])
            self.assertEqual(panel["cols"], [month])
            self.assertEqual(panel["values"], values)
            self.assertEqual(view, create_monthly_returns_chart(
                sources, window_name=name, **options,
            ).to_dict())

    def test_return_and_drawdown_dropdowns_match_individual_windows(self):
        second = BacktestWindow(RANGE, name="second")
        sources = [make_backtest(), make_backtest("beta")]
        for source in sources:
            source.event_runs += [run_of(make_backtest(
                values=(100, 80, 90, 100, 110, 105), window=second,
            ))]
        options = dict(
            engine="event", window_part=WindowPart.TRAIN, chart_height=400,
            benchmarks=[{"btc": pd.Series([100, 120], index=DATES[:2])}],
        )
        for build in (
            create_yearly_returns_chart, create_calendar_returns_chart,
            create_total_returns_chart, create_return_distribution_chart,
            create_drawdown_chart,
        ):
            with self.subTest(builder=build.__name__):
                canvas = build(iter(sources), **options).to_dict()
                self.assertEqual(canvas["selector"]["type"], "dropdown")
                self.assertEqual(list(canvas["charts"]), ["first", "second"])
                for name, spec in canvas["charts"].items():
                    single = build(sources, window_name=name, **options)
                    self.assertIsInstance(single, ChartSpec)
                    self.assertEqual(spec, single.to_dict())

    def test_monthly_heatmap_compares_runs_without_filling_missing_returns(self):
        first = make_backtest()
        second = make_backtest("beta")
        run_of(second).backtest_metrics.monthly_returns = [(0., START + 60 * DAY)]
        panel = create_returns_chart(
            [first, second], kind="heatmap", strategy_labels=True,
        ).to_dict()["panels"][0]
        self.assertEqual(panel["rows"], ["alpha", "beta"])
        self.assertEqual(panel["cols"], ["2025-01", "2025-02", "2025-03"])
        self.assertEqual(panel["values"], [[.1, None, -.2], [None, None, 0.]])
        self.assertEqual(panel["format"], "pct2")

    def test_windowed_yearly_heatmap_keeps_partial_returns_separate(self):
        first = make_backtest()
        second_range = BacktestDateRange(START.replace(month=7), START.replace(month=12))
        second = make_backtest(window=BacktestWindow(second_range, name="second"))
        run_of(second).backtest_metrics.yearly_returns = [(0.0, START)]
        windows = {
            "First": ([first, second], RANGE),
            "Second": ([first, second], second_range),
        }
        canvas = yearly_return_heatmap(
            windows, layout="stack", chart_height=700, height=2400,
            strategy_labels=True, theme="terminal",
        )
        self.assertEqual(
            canvas.to_dict(), yearly_returns_heatmap(
                windows, layout="stack", chart_height=700,
                strategy_labels=True, theme="terminal",
            ).to_dict(),
        )
        spec = canvas.to_dict()
        self.assertEqual(spec["selected"], ["First", "Second"])
        self.assertEqual(spec["columns"], 1)
        self.assertEqual(spec["selector"]["type"], "checkboxes")
        self.assertEqual(spec["chartHeight"], 700)
        self.assertIn("height:2400px;", canvas._repr_html_())
        for name, value in (("First", .3), ("Second", 0.)):
            panel = spec["charts"][name]["panels"][0]
            self.assertEqual(panel["rows"], ["alpha"])
            if hasattr(Heatmap, "cell_label_suffixes"):
                self.assertEqual(panel["cols"], ["2025"])
                self.assertEqual(panel["cellLabelSuffixes"], [[" (partial)"]])
            else:
                self.assertEqual(panel["cols"], ["2025 (partial)"])
            self.assertEqual(panel["values"], [[value]])

    def test_yearly_heatmap_marks_only_partial_values_in_a_mixed_column(self):
        full_year = BacktestDateRange(START, START.replace(month=12, day=31))
        full = make_backtest("full", window=BacktestWindow(full_year, name="full"))
        partial = make_backtest("partial")
        spec = yearly_return_heatmap(
            {"Mixed": ([full, partial], full_year)}, strategy_labels=True,
        ).to_dict()
        panel = spec["charts"]["Mixed"]["panels"][0]
        self.assertEqual(panel["rows"], ["full", "partial"])
        self.assertEqual(panel["values"], [[.3], [.3]])
        if hasattr(Heatmap, "cell_label_suffixes"):
            self.assertEqual(panel["cols"], ["2025"])
            self.assertEqual(panel["cellLabelSuffixes"], [[None], [" (partial)"]])
        else:
            self.assertEqual(panel["cols"], ["2025 (includes partial)"])

    def test_windowed_monthly_heatmap_compounds_covered_months_per_year(self):
        dates = BacktestDateRange(
            START.replace(year=2024, month=11), START.replace(year=2026, month=2),
        )
        backtest = make_backtest(window=BacktestWindow(dates, name="cross-year"))
        run_of(backtest).backtest_metrics.monthly_returns = [
            (.5, dates.start_date.replace(month=10)),
            (.1, dates.start_date),
            (-.2, dates.start_date.replace(month=12)),
        ] + [
            (.1, START.replace(month=month)) for month in range(1, 13)
        ] + [(0., START.replace(year=2026))]
        windows = {"Cross-year": (backtest, dates)}
        canvas = monthly_return_heatmap(windows, strategy_labels=True)
        spec = canvas.to_dict()
        self.assertEqual(spec, monthly_returns_heatmap(
            windows, strategy_labels=True,
        ).to_dict())
        self.assertEqual(spec["selector"]["type"], "dropdown")
        panel = spec["charts"]["Cross-year"]["panels"][0]
        self.assertEqual(panel["rows"], ["alpha"])
        values = dict(zip(panel["cols"], panel["values"][0]))
        self.assertIsNone(values["Oct 2024"])
        self.assertAlmostEqual(values["Year 2024 (partial)"], 1.1 * .8 - 1)
        self.assertAlmostEqual(values["Year 2025"], 1.1 ** 12 - 1)
        self.assertEqual(values["Jan 2026"], 0.)
        self.assertIsNone(values["Feb 2026"])
        self.assertIsNone(values["Year 2026 (partial)"])

    def test_multiple_equity_benchmarks_use_id_labels_and_normalize_independently(self):
        btc = pd.Series([50., 60.], index=DATES[[0, -1]])
        eth = pd.Series([200., 180.], index=DATES[[1, -1]])
        spec = equity_drawdowns(
            {"First": (make_backtest("BTC/EUR"), RANGE)},
            benchmarks=[{"btc": btc}, {"eth": eth}],
            benchmark_labels=[{"btc": "BTC/EUR"}], strategy_labels=True,
        ).to_dict()["charts"]["First"]
        columns = spec["data"]["columns"]
        self.assertAlmostEqual(columns["benchmark"][-1], 1.2)
        self.assertAlmostEqual(columns["benchmark_1"][-1], .9)
        self.assertEqual(
            [line["label"] for line in spec["panels"][0]["overlays"]],
            ["BTC/EUR", "eth"],
        )
        self.assertNotEqual(spec["panels"][0]["indicator"]["label"], "BTC/EUR")
        self.assertEqual(
            [line["label"] for line in spec["panels"][1]["overlays"]],
            ["BTC/EUR", "eth"],
        )
        self.assertIsNone(columns["series_2"][0])
        np.testing.assert_allclose(columns["series_2"][1:], [0., 0., 0., 0., -.1])
        with self.assertRaisesRegex(ValueError, "either benchmark or benchmarks"):
            equity_chart(make_backtest(), RANGE, benchmark=btc, benchmarks=[{"btc": btc}])

    def test_all_return_heatmaps_use_window_prices_without_lookahead(self):
        dates = BacktestDateRange(START, START.replace(month=4, day=2))
        backtest = make_backtest(window=BacktestWindow(dates, name="partial"))
        prices = pd.Series(
            [100., 110., 121., 133.1, 200.],
            index=[
                START - DAY, START.replace(month=1, day=31),
                START.replace(month=2, day=28), dates.end_date, dates.end_date + DAY,
            ],
        )
        options = {
            "benchmarks": [{"btc": prices}],
            "benchmark_labels": [{"btc": "Bitcoin"}],
        }
        windows = {"Partial": (backtest, dates)}
        monthly = monthly_return_heatmap(windows, **options).to_dict()
        panel = monthly["charts"]["Partial"]["panels"][0]
        self.assertEqual(panel["rows"][-1], "Bitcoin")
        row = panel["values"][-1]
        self.assertIsNone(row[2])
        self.assertIsNone(row[-1])
        np.testing.assert_allclose([row[0], row[1], row[3]], [.1] * 3)
        yearly = yearly_return_heatmap(windows, **options).to_dict()
        np.testing.assert_allclose(
            yearly["charts"]["Partial"]["panels"][0]["values"][-1], [.331],
        )
        generic = create_returns_chart(backtest, kind="heatmap", **options).to_dict()
        calendar = create_calendar_returns_chart(backtest, **options).to_dict()
        self.assertEqual(generic["panels"][0]["rows"][-1], "Bitcoin")
        self.assertEqual(calendar["panels"][-1]["title"], "Bitcoin: monthly returns")
        self.assertEqual(
            calendar["panels"][-1]["values"][0][:4], generic["panels"][0]["values"][-1],
        )

    def test_combined_risk_matches_individual_series_per_window(self):
        source = make_backtest()
        source.event_runs += [run_of(make_backtest(
            window=BacktestWindow(RANGE, name="second"),
        ))]
        for run in source.event_runs:
            run.backtest_metrics.rolling_sharpe_ratio = [(1.2, START)]
            run.backtest_metrics.rolling_sortino_ratio = [(1.6, START)]
            run.backtest_metrics.rolling_volatility = [(.25, START)]
        options = dict(backtest=source, engine="event")
        view = create_rolling_risk_chart(
            metric="all", chart_height=800, height=1000, **options,
        )
        self.assertIn(
            "height:1000px;", view.display_in_jupyter(mode="inline")._repr_html_(),
        )
        canvas = view.to_dict()
        self.assertEqual(list(canvas["charts"]), ["first", "second"])
        combined = canvas["charts"]["first"]
        self.assertEqual(combined["display"]["chartMinHeight"], 800)
        metrics = ["sharpe", "sortino", "volatility"]
        self.assertEqual([p["id"] for p in combined["panels"]], metrics)
        for metric in metrics:
            single = create_rolling_risk_chart(
                **options, window_name="first", metric=metric,
            ).to_dict()
            self.assertEqual(
                combined["data"]["columns"][f"{metric}_0"],
                single["data"]["columns"]["series_0"],
            )
        for metric, builder in (
            ("sharpe", create_rolling_sharpe_chart),
            ("sortino", create_rolling_sortino_chart),
            ("volatility", create_rolling_volatility_chart),
        ):
            chart = builder(**options, window_name="first")
            self.assertEqual(
                chart.to_dict()["data"]["columns"]["series_0"],
                combined["data"]["columns"][f"{metric}_0"],
            )

    def test_window_charts_share_dates_but_keep_strategy_metrics(self):
        sources = [make_backtest(), make_backtest("beta")]
        prices = pd.DataFrame({"Close": [10, 11, 10, 9, 10, 12]}, index=DATES)
        options = dict(backtests=sources, engine="event", chart_height=400)
        timeline = create_backtest_window_chart(**options, reference=prices)
        self.assertEqual(len(timeline.to_dict()["panels"][0]["overlays"]), 1)
        comparison = create_window_comparison_chart(**options).to_dict()
        self.assertEqual(comparison["panels"][0]["categories"], [
            "alpha / first (train)", "beta / first (train)",
        ])
        second = BacktestWindow(BacktestDateRange(DATES[3], DATES[-1]), name="late")
        sources[0].event_runs += [run_of(make_backtest(window=second))]
        assets = {"A": prices, "B": pd.DataFrame(
            {"Close": [10, 11, 10, 9, 8, 8]}, index=DATES,
        )}
        charts = create_window_correlation_chart(
            **options, assets_data=assets,
        ).to_dict()["charts"]
        self.assertEqual(list(charts), ["first", "late"])
        self.assertAlmostEqual(charts["late"]["panels"][0]["values"][0][1], 1.)
        self.assertLess(charts["first"]["panels"][0]["values"][0][1], 1.)

    def test_rolling_sharpe_reads_bundle_history_without_recalculating(self):
        source = make_backtest()
        source.risk_free_rate = 0.0
        run_of(source).backtest_metrics.rolling_sharpe_ratio = [
            (np.nan, START), (1.75, START + DAY + timedelta(hours=22)),
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "alpha.obtf"
            source.save_bundle(path)
            loaded = Backtest.open(path)
            self.assertEqual(loaded.risk_free_rate, 0.0)
            chart = create_rolling_sharpe_chart(backtest=loaded).to_dict()
            self.assertEqual(chart["data"]["columns"]["series_0"], [None, 1.75])
            with self.assertRaisesRegex(
                ValueError, "rolling_sortino_ratio, rolling_volatility",
            ):
                create_rolling_risk_chart(loaded, metric="all")

    def test_rolling_risk_requires_recorded_aligned_histories(self):
        source = make_backtest()
        with self.assertRaisesRegex(ValueError, "rolling_sharpe_ratio"):
            create_rolling_sharpe_chart(source)
        metrics = run_of(source).backtest_metrics
        metrics.rolling_sharpe_ratio = [(1.2, START)]
        metrics.rolling_sortino_ratio = [(1.6, START + DAY)]
        metrics.rolling_volatility = [(.25, START)]
        with self.assertRaisesRegex(ValueError, "inconsistent rolling"):
            create_rolling_risk_chart(source, metric="all")

    def test_rolling_risk_generated_and_round_tripped_without_snapshots(self):
        source = make_backtest(window=BacktestWindow(
            BacktestDateRange(START, START + 30 * DAY), name="month",
        ))
        run = run_of(source)
        returns = np.tile([.02, -.01], 15)
        values = 100 * np.cumprod(np.r_[1, 1 + returns])
        run.portfolio_snapshots = [
            PortfolioSnapshot(created_at=START + i * DAY, total_value=value,
                              unallocated=value, cash_flow=0)
            for i, value in enumerate(values)
        ]
        run.backtest_metrics = create_backtest_metrics(run, .0365)
        run.portfolio_snapshots = []
        with TemporaryDirectory() as directory:
            path = Path(directory) / "alpha.obtf"
            source.save_bundle(path)
            chart = create_rolling_risk_chart(
                Backtest.open(path), metric="all",
            ).to_dict()
        excess = returns - .0365 / 365
        numerator = excess.mean() * np.sqrt(365)
        downside = np.sqrt(np.mean(np.minimum(excess, 0) ** 2))
        for metric, expected in (
            ("sharpe", numerator / returns.std(ddof=1)),
            ("sortino", numerator / downside),
            ("volatility", returns.std(ddof=1) * np.sqrt(365)),
        ):
            with self.subTest(metric=metric):
                result = chart["data"]["columns"][f"{metric}_0"]
                self.assertEqual(result[:-1], [None] * 29)
                self.assertAlmostEqual(result[-1], expected)

    def test_correlation_uses_common_return_dates_and_null_for_constant(self):
        first = make_backtest()
        second = make_backtest("beta")
        constant = make_backtest("constant", (100,) * 6)
        panel = create_correlation_chart(
            [first, second, constant],
        ).to_dict()["panels"][0]
        self.assertAlmostEqual(panel["values"][0][1], 1)
        self.assertIsNone(panel["values"][0][2])

    def test_portfolio_views_are_labeled_cost_not_invented_market_value(self):
        backtest = make_backtest()
        activity(backtest)
        for view in ("cash", "allocation", "exposure", "contribution"):
            with self.subTest(view=view):
                spec = create_portfolio_chart(backtest, view=view).to_dict()
                json.dumps(spec, allow_nan=False)
                if view in ("allocation", "exposure"):
                    self.assertIn("cost", spec["panels"][0]["title"].lower())
        exposure = create_portfolio_chart(
            backtest, view="exposure",
        ).to_dict()["data"]["columns"]
        self.assertEqual(exposure["series_0"], [25] * 6)
        self.assertEqual(exposure["series_1"], [10] * 6)
        self.assertEqual(exposure["series_2"], [15] * 6)
        contribution = create_portfolio_chart(
            backtest, view="contribution",
        ).to_dict()["panels"][0]
        self.assertEqual(contribution["values"], [8])

    def test_price_activity_and_tables_use_recorded_prices_fees_and_status(self):
        backtest = make_backtest()
        activity(backtest)
        frame = pd.DataFrame({
            "Open": 100., "High": 115., "Low": 95., "Close": 110.,
            "Volume": 1000., "EMA": [np.nan, 101, 102, 103, 104, 105],
        }, index=DATES)
        original = frame.copy()
        chart = create_price_chart(
            backtest, frame, symbol="BTC", indicators=["EMA"],
        ).to_dict()
        labels = [marker["label"] for marker in chart["data"]["markers"]]
        for label in (
            "Order submitted", "Recorded fill", "Entry", "Exit fill",
            "Stop loss triggered (threshold)", "Take profit triggered (threshold)",
        ):
            self.assertIn(label, labels)
        self.assertIsNone(chart["data"]["columns"]["indicator_0"][0])
        pd.testing.assert_frame_equal(frame, original)
        trades = create_trades_table(backtest).to_dict()
        self.assertEqual(trades["rows"][0][-2:], [8, 2])
        orders = create_orders_table(backtest).to_dict()
        self.assertEqual(orders["rows"][0][-4:], [1, 0, 1, "USD"])
        rules = create_protective_rules_table(backtest).to_dict()
        self.assertEqual(len(rules["rows"]), 2)
        self.assertIn("Stop loss", rules["rows"][0])

    def test_index_filters_scope_all_views_and_individual_selection(self):
        backtest = make_backtest()
        backtest.vector_runs = [run_of(backtest)]
        other = Backtest(
            "alpha", study_name="other", event_runs=[run_of(make_backtest())],
        )
        backtest.add_study(other.get_study("other"))
        backtest.event_runs = [run_of(backtest), BacktestRun(
            backtest_window=BacktestWindow(RANGE, name="second"),
            backtest_metrics=BacktestMetrics(
                backtest_window=WINDOW, equity_curve=[(50, START), (60, DATES[-1])],
            ),
        )]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "alpha.obtf"
            backtest.save_bundle(path)
            index = BacktestIndex(directory, pd.DataFrame([{
                "algorithm_id": "alpha", "study_name": "default",
                "engine_type": "event", "bundle_path": "alpha.obtf",
            }]))
            selected = index.filter(study="default", window="second")
            result = create_layered_equity_chart(
                selected, RANGE,
            ).to_dict()
            self.assertEqual(result["data"]["columns"]["equity_0"], [1, 1.2])
            charts = create_drawdown_chart(index).to_dict()["charts"]
            self.assertEqual(list(charts), ["first", "second"])
            for chart in charts.values():
                self.assertEqual(list(chart["data"]["columns"]), ["series_0"])
            self.assertEqual(
                len(create_study_results_table(
                    selected,
                ).to_dict()["rows"]), 1,
            )
            with self.assertRaisesRegex(ValueError, "exactly one"):
                create_portfolio_chart(index)
            wrong_engine = index.filter(lambda row: False)
            with self.assertRaisesRegex(ValueError, "No backtest runs"):
                create_drawdown_chart(wrong_engine)

    def test_single_equity_chart_selects_one_run_and_sizes_browser(self):
        source = make_backtest()
        source.vector_runs = [run_of(make_backtest(values=(50, 55, 60, 65, 70, 75)))]
        with self.assertRaisesRegex(ValueError, "not both"):
            create_equity_chart(source, backtest=source)
        with self.assertRaisesRegex(ValueError, "No backtest runs"):
            create_equity_chart(source, window_part=WindowPart.TEST)
        chart = create_equity_chart(
            backtest=source, engine="vector", window_name="first",
            window_part=WindowPart.TRAIN, chart_height=700,
            benchmarks=[{"btc": pd.Series([50., 60.], index=DATES[[0, -1]])}],
            benchmark_labels=[{"btc": "BTC/EUR"}],
        )
        spec = chart.to_dict()
        self.assertEqual(spec["data"]["columns"]["equity_0"][-1], 1.5)
        self.assertEqual(spec["data"]["columns"]["benchmark"][-1], 1.2)
        self.assertEqual(spec["panels"][0]["overlays"][0]["label"], "BTC/EUR")
        with patch.object(ChartSpec, "show") as show:
            chart.show()
            show.assert_called_once_with(height=700)

    def test_equity_views_group_strategies_by_selected_window(self):
        second = BacktestWindow(BacktestDateRange(DATES[2], DATES[-1]), name="second")
        sources = [make_backtest("alpha"), make_backtest("beta")]
        for source in sources:
            source.event_runs += [run_of(make_backtest(window=second))]
        options = dict(
            title="Strategies", engine="event", window_part=WindowPart.TRAIN,
            benchmarks=[{"btc": pd.Series([10, 20, 40], index=DATES[[0, 2, -1]])}],
            chart_height=400, height=1200,
        )
        for build, panels in ((create_equity_chart, 1), (create_equity_drawdown_chart, 2)):
            with self.subTest(builder=build.__name__):
                one = build(backtests=sources, window_name="first", **options)
                self.assertIsInstance(one, ChartSpec)
                spec = one.to_dict()
                self.assertEqual(spec["display"]["chartMinHeight"], 400)
                self.assertEqual(spec["panels"][0]["title"], "Strategies")
                self.assertEqual(len(spec["panels"]), panels)
                for panel in spec["panels"]:
                    self.assertEqual([line["label"] for line in panel["overlays"]], ["beta", "btc"])
                canvas = build(backtests=iter(sources), layout="stack", **options)
                self.assertIn("height:1200px;", canvas._repr_html_())
                grid = canvas.to_dict()
                self.assertEqual(grid["layout"], "grid")
                self.assertEqual(grid["chartHeight"], 400)
                self.assertEqual(list(grid["charts"]), ["first", "second"])
                self.assertEqual(
                    [view["data"]["columns"]["benchmark"][-1] for view in grid["charts"].values()],
                    [4, 2],
                )
                self.assertEqual(build(sources, **options).to_dict()["layout"], "single")

    def test_index_filters_engine_algorithm_and_recorded_window_part(self):
        split = BacktestWindow(
            RANGE, BacktestDateRange(START + 6 * DAY, START + 9 * DAY),
            name="split",
        )
        train = run_of(make_backtest())
        test = run_of(make_backtest(window=split))
        source = Backtest("alpha", vector_runs=[train, test], event_runs=[train])
        source.get_study("default").backtest_windows = [split]
        with TemporaryDirectory() as directory:
            source.save_bundle(Path(directory) / "alpha.obtf")
            rows = [
                row.to_flat_dict()
                for row in source.index_rows(bundle_path="alpha.obtf")
            ]
            rows.append({**rows[0], "algorithm_id": "beta", "bundle_path": "missing.obtf"})
            index = BacktestIndex(directory, pd.DataFrame(rows))
            selected = index.filter(
                engine="vector", study="default", algorithm_id="alpha",
                window_name="split", window_part=WindowPart.TRAIN,
            )
            self.assertEqual(selected.df["number_of_runs"].tolist(), [1])
            loaded = selected.first()
            self.assertIsInstance(create_equity_drawdown_chart(backtests=selected), ChartSpec)
            self.assertEqual([r.window_role for r in loaded.vector_runs], ["train"])
            self.assertFalse(loaded.event_runs)
            self.assertIsNone(selected.filter(window_name="missing").first())
            chart = create_equity_chart(
                loaded, engine="vector", window_name="split",
                window_part=WindowPart.TRAIN,
            )
            self.assertEqual(chart.to_dict()["data"]["columns"]["equity_0"][-1], 1.2)
            with patch.object(Backtest, "open", side_effect=AssertionError):
                events = index.filter(
                    engine=BacktestEngine.EVENT_DRIVEN, algorithm_id="alpha",
                )
                self.assertEqual(events.get_engine_types(), ["event"])
            self.assertEqual(len(events.filter(window_part=WindowPart.TEST)), 0)
            with self.assertRaises(ValueError):
                index.filter(window=0, window_name="split")

    def test_index_window_filter_rebuilds_summaries_and_scopes_all_views(self):
        source = make_backtest()
        second_range = BacktestDateRange(DATES[2], DATES[-1])
        named_window = BacktestWindow(second_range, name="second")
        # The study keeps the name even when the persisted run does not.
        source.get_study("default").backtest_windows = [WINDOW, named_window]
        source.event_runs += [BacktestRun(
            backtest_window=BacktestWindow(second_range),
            backtest_metrics=BacktestMetrics(
                backtest_window=BacktestWindow(second_range),
                equity_curve=[(50, DATES[2]), (60, DATES[-1])],
                sharpe_ratio=3.0,
                cagr=.2,
            ),
        )]
        other = Backtest(
            "alpha", study_name="other", event_runs=[run_of(make_backtest())],
        )
        source.add_study(other.get_study("other"))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "alpha.obtf"
            source.save_bundle(path)
            index = BacktestIndex(directory, pd.DataFrame([
                {**row.to_flat_dict(), "summary.sharpe_ratio": 99.0}
                for row in source.index_rows(bundle_path=path.name)
            ]))
            with patch.object(Backtest, "open", side_effect=AssertionError):
                study_index = index.filter(study="default")
                self.assertEqual(study_index.get_study_names(), ["default"])

            for window in (named_window, "second", 1):
                with self.subTest(window=window):
                    selected = study_index.filter(
                        lambda row: row["summary.sharpe_ratio"] < 4,
                        window=window,
                    )
                    self.assertEqual(selected.df["number_of_runs"].tolist(), [1])
                    self.assertEqual(
                        selected.df["summary.sharpe_ratio"].tolist(), [3.0],
                    )
                    self.assertEqual(
                        create_metrics_table(selected, metrics=["sharpe_ratio"])
                        .to_dict()["rows"],
                        [["alpha", "default", "event", None, 3.0]],
                    )
                    self.assertEqual(
                        equity_chart(selected, RANGE).to_dict()["data"]["columns"]
                        ["equity_0"],
                        [1, 1.2],
                    )
                    loaded = selected.load_backtests()
                    self.assertEqual(len(loaded[0].get_runs("event", "default")), 1)
                    self.assertEqual(selected.get_backtest("alpha").list_studies(), ["default"])
                    self.assertEqual(len(selected.filter(window="missing")), 0)
            self.assertEqual(len(index.get_backtest("alpha").get_runs("event", "default")), 2)
            self.assertEqual(index.df["summary.sharpe_ratio"].tolist(), [99.0, 99.0])
            table = backtest_table(
                index, study="default", window="second", engine=BacktestEngine.EVENT_DRIVEN,
            ).to_dict()
            self.assertEqual(len(table["rows"]), 1)
            row = dict(zip(table["columns"], table["rows"][0]))
            self.assertEqual(row["Study"], "default")
            self.assertEqual(row["Engine"], "event")
            self.assertEqual(row["CAGR %"], 20.)
            self.assertEqual(row["Sharpe"], 3.)
            with self.assertRaisesRegex(ValueError, "No backtest runs"):
                backtest_table(index, study="default", window="second", engine="vector")

    def test_summary_table_is_lazy_numeric_and_exposes_recorded_coverage(self):
        index = BacktestIndex(".", pd.DataFrame([{
            "algorithm_id": "alpha", "study_name": "out-of-sample",
            "engine_type": "event", "summary.sharpe_ratio": 1.5,
            "summary.duration_weighted_mean_window_cagr": .1,
            "summary.duration_weighted_mean_window_sharpe_ratio": 1.7,
            "summary.capital_weighted_window_return": None,
            "summary.statistic_coverage": json.dumps({
                "sharpe_ratio": {
                    "valid_window_count": 1, "missing_window_ids": [1],
                    "reason": "nonfinite_value",
                },
                "capital_weighted_window_return": {
                    "valid_window_count": 1, "missing_window_ids": [1],
                    "reason": "missing_capital",
                },
            }),
        }]))
        with patch.object(Backtest, "open", side_effect=AssertionError), \
                patch.object(index, "iter_backtests", side_effect=AssertionError):
            table = create_metrics_table(
                index, metrics=["sharpe_ratio", "capital_weighted_window_return"],
                benchmark={"sharpe_ratio": 1.0},
            ).to_dict()
            summary = backtest_table(index, study="out-of-sample", engine="event").to_dict()
            row = dict(zip(summary["columns"], summary["rows"][0]))
            self.assertEqual(row["CAGR %"], 10.)
            self.assertEqual(row["Sharpe"], 1.7)
            self.assertEqual(
                backtest_table(index, study="out-of-sample", engine="vector").to_dict()["rows"],
                [],
            )
        self.assertEqual(table["rows"][0][-2:], [1.5, "Unavailable"])
        self.assertEqual(table["annotations"][0]["label"], "1 of 2 windows")
        self.assertEqual(table["rows"][1][0], "Benchmark")
        single = index.df.copy()
        single["summary.statistic_coverage"] = None
        table = create_metrics_table(
            BacktestIndex(".", single), metrics=["sharpe_ratio"],
        ).to_dict()
        self.assertNotIn("annotations", table)
        run_table = create_metrics_table(
            make_backtest(), level="run", metrics=["total_net_gain_percentage"],
        ).to_dict()
        self.assertEqual(run_table["rows"][0][-1], 20)

    def test_default_summary_keeps_aggregate_rows_and_compact_columns(self):
        aggregate = {
            "algorithm_id": "alpha", "study_name": "demo", "engine_type": "vector",
            "universe_key": None, "summary.duration_weighted_mean_window_cagr": .12,
            "summary.worst_window_max_drawdown": -.08, "summary.window_count_evaluated": 3,
        }
        universe = {
            **aggregate, "universe_key": "btc", "summary.duration_weighted_mean_window_cagr": .2,
        }
        index = BacktestIndex(".", pd.DataFrame([aggregate, universe]))
        summary = backtest_table(index).to_dict()
        self.assertEqual(summary["columns"], [
            "Strategy", "Study", "Engine", "CAGR %", "Sharpe", "Sortino", "Calmar",
            "Max DD %", "Volatility %", "Profit Factor", "Win Rate %", "Trades",
        ])
        self.assertEqual(len(summary["rows"]), 1)
        row = dict(zip(summary["columns"], summary["rows"][0]))
        self.assertEqual(row["CAGR %"], 12.)
        self.assertEqual(row["Max DD %"], -8.)
        diagnostic = backtest_table(index, metrics=["window_count_evaluated"]).to_dict()
        self.assertEqual(diagnostic["rows"], [
            ["alpha", "demo", "vector", None, 3], ["alpha", "demo", "vector", "btc", 3],
        ])
        scoped = backtest_table(index.filter(lambda row: row["universe_key"] == "btc")).to_dict()
        self.assertEqual(scoped["rows"][0][scoped["columns"].index("Universe")], "btc")

    def test_metrics_table_rounds_numeric_values_and_adds_price_benchmarks(self):
        btc = pd.Series(
            [90., 100., 110., 99., 111.23456, 400.],
            index=[
                DATES[0] - DAY, DATES[0], DATES[1], DATES[2], DATES[-1], DATES[-1] + DAY,
            ],
        )
        backtest = make_backtest()
        run_of(backtest).backtest_metrics.sharpe_ratio = 1.23456
        options = {
            "precision": 2, "benchmarks": [{"btc": btc}],
            "benchmark_labels": [{"btc": "Bitcoin"}],
        }
        table = backtest_table(
            backtest, level="run",
            metrics=["total_net_gain_percentage", "max_drawdown", "sharpe_ratio", "win_rate"],
            **options,
        )
        rows = table.sort_by("Net Gain %").to_dict()["rows"]
        self.assertEqual(rows[0][0], "Bitcoin")
        self.assertEqual(rows[0][-4:-2], [11.23, -10.0])
        self.assertEqual(rows[0][-1], "Unavailable")
        self.assertEqual(rows[1][-2], 1.23)

        summary = backtest_table(
            [backtest, make_backtest("beta")],
            metrics=["capital_weighted_window_return", "window_count_evaluated", "number_of_trades"],
            **options,
        ).to_dict()
        self.assertEqual(summary["rows"][-1], [
            "Bitcoin", "default", "event", None, 11.23, 1, "Unavailable",
        ])
        with self.assertRaisesRegex(ValueError, "precision must be"):
            backtest_table(backtest, precision=True)
        with self.assertRaisesRegex(ValueError, "either benchmark or benchmarks"):
            backtest_table(backtest, benchmark={}, **options)

    def test_table_title_and_theme_are_preserved_when_sorting(self):
        table = backtest_table(
            make_backtest(), level="run", title="First window", theme="terminal",
        )
        sorted_table = table.sort_by("Sharpe").to_dict()
        self.assertEqual(sorted_table["title"], "First window")
        self.assertEqual(sorted_table["theme"], "terminal-dark")
        self.assertEqual(
            create_trades_table(make_backtest(), theme=Theme.finterion_dark).to_dict()["theme"],
            "finterion-dark",
        )

    def test_window_comparison_timeline_and_stored_monte_carlo(self):
        backtest = make_backtest()
        test = BacktestMonteCarloTest(
            backtest_window=WINDOW, real_metrics=run_of(backtest).backtest_metrics,
            permutated_metrics=[
                BacktestMetrics(backtest_window=WINDOW, sharpe_ratio=value)
                for value in (1, 2, np.nan)
            ],
        )
        backtest.get_study("default").get_engine("event").monte_carlo_tests = [test]
        panel = create_monte_carlo_chart(backtest).to_dict()["panels"][0]
        self.assertEqual(panel["values"], [1, 2])
        self.assertIn("2 of 3 permutations", panel["title"])
        comparison = create_window_comparison_chart(backtest).to_dict()
        self.assertEqual(comparison["panels"][0]["values"], [.2])
        reference = pd.DataFrame({"Close": [100] * 6}, index=DATES)
        with patch.object(socket.socket, "connect", side_effect=AssertionError):
            chart = create_window_chart(backtest, reference)
            with TemporaryDirectory() as directory:
                path = Path(directory) / "window.html"
                chart.save(path)
                self.assertIn("<html", path.read_text().lower())

    def test_empty_tables_keep_columns_and_missing_charts_fail_explicitly(self):
        backtest = make_backtest()
        for builder in (
            create_orders_table, create_trades_table, create_protective_rules_table,
        ):
            table = builder(backtest).to_dict()
            self.assertEqual(table["rows"], [])
            self.assertGreater(len(table["columns"]), 5)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            create_monte_carlo_chart(backtest)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            create_portfolio_chart(backtest, view="contribution")

    def test_numeric_sort_keeps_unavailable_last_and_remaps_coverage(self):
        index = BacktestIndex(".", pd.DataFrame([
            {"algorithm_id": name, "summary.sharpe_ratio": value,
             "summary.statistic_coverage": (
                 {"sharpe_ratio": {
                     "valid_window_count": 1, "missing_window_ids": [1],
                     "reason": "missing_value",
                 }} if name == "two" else None
             )}
            for name, value in (
                ("two", Decimal("2")), ("ten", 10), ("missing", None),
            )
        ]))
        original = create_metrics_table(index, metrics=["sharpe_ratio"])
        sorted_table = original.sort_by("Sharpe", descending=True).to_dict()
        self.assertEqual(
            [row[0] for row in sorted_table["rows"]], ["ten", "two", "missing"],
        )
        self.assertEqual(sorted_table["annotations"][0]["row"], 1)
        self.assertEqual(original.to_dict()["rows"][0][0], "two")
        with self.assertRaisesRegex(ValueError, "Unknown"):
            original.sort_by("not a column")

    def test_recorded_coverage_reaches_markdown_mcp_and_html_report(self):
        from investing_algorithm_framework.cli.mcp_server import _metrics_table

        backtest = make_backtest()
        backtest.regenerate_summaries()
        summary = backtest.get_summary("event", study="default")
        summary.sharpe_ratio = 1.5
        summary.portfolio_cagr = None
        summary.statistic_coverage = {
            "sharpe_ratio": {
                "valid_window_count": 1, "missing_window_ids": [1],
                "reason": "nonfinite_value",
            },
            "portfolio_cagr": {
                "valid_window_count": 1, "missing_window_ids": [1],
                "reason": "missing_equity",
            },
        }
        markdown = create_backtest_metrics_table(
            [backtest], engine="event", metrics=[
                ("sharpe_ratio", "Sharpe", "{:.2f}"), "portfolio_cagr",
            ],
        )
        self.assertIn("1.50 (1 of 2 windows", markdown)
        self.assertIn("Unavailable (1 of 2 windows; missing_equity)", markdown)
        self.assertIn("1.5 (1 of 2 windows", _metrics_table(backtest))
        strategy = BacktestReport(
            backtests=[backtest],
        )._build_strategies_data()[0]
        self.assertEqual(
            strategy["statisticCoverage"][0]["value"],
            "1.50 (1 of 2 windows; nonfinite_value)",
        )
        del summary.statistic_coverage
        single = create_backtest_metrics_table(
            [backtest], engine="event", metrics=["sharpe_ratio"],
        )
        self.assertNotIn("of 2 windows", single)

    def test_offline_gallery_covers_all_families_with_real_index_entry_points(self):
        from examples.chart_and_tables.demo import (
            build_views, create_demo_data, gallery_html,
        )

        with TemporaryDirectory() as directory, patch.object(
            socket.socket, "connect", side_effect=AssertionError("Network"),
        ):
            index, prices = create_demo_data(Path(directory))
            data = build_views(index, prices)
            self.assertEqual(
                [(view["name"], view["error"]) for view in data["views"]
                 if "error" in view], [],
            )
            for view in data["views"]:
                spec = view["spec"]
                if spec.get("data", {}).get("bars"):
                    with self.subTest(view=view["name"]):
                        self.assertEqual(
                            spec["display"]["initialZoom"], {"x": 100},
                        )
            metrics = next(view["spec"] for view in data["views"]
                           if view["name"] == "Summary metrics")
            self.assertTrue(any(
                isinstance(cell, (int, float))
                for row in metrics["rows"] for cell in row[4:]
            ))
            html = gallery_html(data)
            self.assertIn("Supplied close-price benchmark", html)
            self.assertNotIn("/*__GALLERY_DATA__*/ null", html)
            self.assertIn("table", html)
