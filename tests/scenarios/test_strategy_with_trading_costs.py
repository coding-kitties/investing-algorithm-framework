"""
Tests for TradingCost — verifies fees and slippage are correctly
applied in the vector and event backtest engines.

Uses the same compact CSV as the scaling rule tests
(OHLCV_BTC-EUR_BITVAVO_2h_SCALING_FAST.csv).

Price pattern:
  Rows 1-5: warmup (Close=100)
  Row 6: Close=110 → BUY
  Row 16: Close=90 → SELL

Without costs:  net_gain = (90 - 110) * amount = -20 * amount
With slippage:  buy fills higher, sell fills lower → worse P&L
With fees:      fee deducted from capital and proceeds → worse P&L
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase

import pandas as pd

from investing_algorithm_framework import (
    TradingStrategy, DataSource, TimeUnit, DataType,
    create_app, BacktestDateRange, PositionSize,
    RESOURCE_DIRECTORY, CSVOHLCVDataProvider, TradingCost,
    Schedule, SignalSide, signal_series_from_column,
    Study, Universe, BacktestWindow, BacktestEngine, ExecutionConfig,
    Signal, SimulationBlotter, PercentageCommission, PercentageSlippage,
)


CSV_FILENAME = "OHLCV_BTC-EUR_BITVAVO_2h_SCALING_FAST.csv"
WARMUP = 5
START_DATE = datetime(2020, 12, 20, 10, 0, 0, tzinfo=timezone.utc)
END_DATE = datetime(2020, 12, 21, 8, 0, 0, tzinfo=timezone.utc)
INITIAL_BALANCE = 10000.0


def _make_data_source():
    return DataSource(
        symbol="BTC/EUR",
        data_type=DataType.OHLCV,
        time_frame="2h",
        warmup_window=WARMUP,
        market="BITVAVO",
        identifier="BTC_EUR_OHLCV",
        pandas=True,
    )


# ── Strategy with NO costs (baseline) ──────────────────────────────
class NoCostStrategy(TradingStrategy):
    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]
    data_sources = [_make_data_source()]
    position_sizes = [
        PositionSize(symbol="BTC", percentage_of_portfolio=20.0),
    ]

    def generate_signal_series(self, data):
        df = data["BTC_EUR_OHLCV"].copy()
        df["open_long"] = df['Close'] == 110
        df["close_long"] = df['Close'] == 90
        yield signal_series_from_column(
            df, "open_long", side=SignalSide.OPEN_LONG, symbol="BTC",
        )
        yield signal_series_from_column(
            df, "close_long", side=SignalSide.CLOSE_LONG, symbol="BTC",
        )


# ── Strategy with symbol-level TradingCost via Study.execution_config ──
class SymbolCostStrategy(TradingStrategy):
    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]
    data_sources = [_make_data_source()]
    position_sizes = [
        PositionSize(symbol="BTC", percentage_of_portfolio=20.0),
    ]

    def generate_signal_series(self, data):
        df = data["BTC_EUR_OHLCV"].copy()
        df["open_long"] = df['Close'] == 110
        df["close_long"] = df['Close'] == 90
        yield signal_series_from_column(
            df, "open_long", side=SignalSide.OPEN_LONG, symbol="BTC",
        )
        yield signal_series_from_column(
            df, "close_long", side=SignalSide.CLOSE_LONG, symbol="BTC",
        )


# ── Strategy with fee only (no slippage) ───────────────────────────
class FeeOnlyStrategy(TradingStrategy):
    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]
    data_sources = [_make_data_source()]
    position_sizes = [
        PositionSize(symbol="BTC", percentage_of_portfolio=20.0),
    ]

    def generate_signal_series(self, data):
        df = data["BTC_EUR_OHLCV"].copy()
        df["open_long"] = df['Close'] == 110
        df["close_long"] = df['Close'] == 90
        yield signal_series_from_column(
            df, "open_long", side=SignalSide.OPEN_LONG, symbol="BTC",
        )
        yield signal_series_from_column(
            df, "close_long", side=SignalSide.CLOSE_LONG, symbol="BTC",
        )


# ── Strategy with slippage only (no fee) ───────────────────────────
class SlippageOnlyStrategy(TradingStrategy):
    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]
    data_sources = [_make_data_source()]
    position_sizes = [
        PositionSize(symbol="BTC", percentage_of_portfolio=20.0),
    ]

    def generate_signal_series(self, data):
        df = data["BTC_EUR_OHLCV"].copy()
        df["open_long"] = df['Close'] == 110
        df["close_long"] = df['Close'] == 90
        yield signal_series_from_column(
            df, "open_long", side=SignalSide.OPEN_LONG, symbol="BTC",
        )
        yield signal_series_from_column(
            df, "close_long", side=SignalSide.CLOSE_LONG, symbol="BTC",
        )


# ── Same signals for the event engine ──────────────────────────────
class EventStrategy(TradingStrategy):
    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]
    data_sources = [_make_data_source()]
    position_sizes = [
        PositionSize(symbol="BTC", percentage_of_portfolio=20.0),
    ]

    def generate_signals(self, context, data):
        close = data["BTC_EUR_OHLCV"]["Close"].iloc[-1]
        if close == 110:
            yield Signal(symbol="BTC", side=SignalSide.OPEN_LONG)
        elif close == 90:
            yield Signal(symbol="BTC", side=SignalSide.CLOSE_LONG)


def _run_backtest(
    strategy_class, fee_pct=0.0, slippage_pct=0.0, trading_costs=None,
    engine=BacktestEngine.VECTOR, blotter=None, app=None,
):
    """Run a backtest and return the single closed trade.

    ``trading_costs`` (per-symbol overrides) are configured on the
    Study's ``execution_config`` — the backtest-side replacement for
    the removed per-strategy ``trading_costs`` attribute.
    """
    app = app or create_app()
    if blotter is not None:
        app.set_blotter(blotter)
    app.add_market(
        market="BITVAVO",
        trading_symbol="EUR",
        initial_balance=INITIAL_BALANCE,
        fee_percentage=fee_pct,
        slippage_percentage=slippage_pct,
    )
    csv_path = str(
        Path(__file__).parent.parent / 'resources' / 'test_data'
        / 'ohlcv' / CSV_FILENAME
    )
    app.add_data_provider(
        data_provider=CSVOHLCVDataProvider(
            storage_path=csv_path,
            symbol="BTC/EUR",
            time_frame="2h",
            market="BITVAVO",
            warmup_window=WARMUP,
        ),
        priority=1,
    )
    strategy = strategy_class()
    app.add_strategy(strategy)
    execution_config = (
        ExecutionConfig(trading_costs=list(trading_costs))
        if trading_costs else None
    )
    study = Study(
        universe=Universe(market="BITVAVO", trading_symbol="EUR"),
        backtest_windows=[
            BacktestWindow(train_range=BacktestDateRange(
                start_date=START_DATE,
                end_date=(END_DATE + timedelta(hours=2)
                          if engine == BacktestEngine.EVENT_DRIVEN
                          else END_DATE),
            ))
        ],
        engines=[engine],
        execution_config=execution_config,
    )
    backtests = app.run_backtest(study=study)
    runs = next(backtests.iter_backtests()).get_all_backtest_runs()
    assert len(runs) == 1, f"Expected 1 run, got {len(runs)}"
    trades = runs[0].trades
    closed = [t for t in trades if t.status == "CLOSED"]
    assert len(closed) == 1, f"Expected 1 closed trade, got {len(closed)}"
    return closed[0]


class TestTradingCostVectorBacktest(TestCase):

    # ------------------------------------------------------------------
    # Baseline: no costs
    # ------------------------------------------------------------------
    def test_baseline_no_costs(self):
        """With zero costs, net_gain = (90 - 110) * amount."""
        trade = _run_backtest(NoCostStrategy)
        # Capital = 20% of 10000 = 2000, buy at 110 → amount = 2000/110
        expected_amount = 2000.0 / 110.0
        expected_gain = (90 - 110) * expected_amount
        self.assertAlmostEqual(trade.net_gain, expected_gain, places=4)
        self.assertAlmostEqual(trade.open_price, 110.0, places=4)
        self.assertEqual(trade.total_fees, 0)

    # ------------------------------------------------------------------
    # Symbol-level: fee + slippage
    # ------------------------------------------------------------------
    def test_symbol_level_fee_and_slippage(self):
        """Symbol-level TradingCost (via Study.execution_config) applies
        slippage and fee."""
        trade = _run_backtest(
            SymbolCostStrategy,
            trading_costs=[
                TradingCost(
                    symbol="BTC",
                    fee_percentage=0.1,        # 0.1 %
                    slippage_percentage=0.5,   # 0.5 %
                ),
            ],
        )
        # Slippage 0.5%: buy fills at 110*1.005=110.55
        buy_fill = 110.0 * 1.005
        # Fee 0.1% on capital: buy_fee = 2000 * 0.001 = 2
        capital = 2000.0
        buy_fee = capital * 0.001
        net_capital = capital - buy_fee
        amount = net_capital / buy_fill
        # Sell fills at 90*0.995=89.55
        sell_fill = 90.0 * 0.995
        sell_gross = amount * sell_fill
        sell_fee = sell_gross * 0.001
        expected_gain = sell_gross - sell_fee - net_capital
        self.assertAlmostEqual(trade.open_price, buy_fill, places=2)
        self.assertAlmostEqual(trade.net_gain, expected_gain, places=2)
        self.assertGreater(trade.total_fees, 0)
        # Net gain should be worse than baseline
        baseline = _run_backtest(NoCostStrategy)
        self.assertLess(trade.net_gain, baseline.net_gain)

    # ------------------------------------------------------------------
    # Fee only
    # ------------------------------------------------------------------
    def test_fee_only(self):
        """Fee reduces capital and proceeds, slippage=0 → price unchanged."""
        trade = _run_backtest(
            FeeOnlyStrategy,
            trading_costs=[
                TradingCost(
                    symbol="BTC",
                    fee_percentage=1.0,  # 1 % fee (big for clear effect)
                ),
            ],
        )
        # buy at exactly 110 (no slippage)
        self.assertAlmostEqual(trade.open_price, 110.0, places=4)
        # Fee 1%: buy_fee = 2000*0.01 = 20
        capital = 2000.0
        buy_fee = capital * 0.01
        amount = (capital - buy_fee) / 110.0
        sell_gross = amount * 90.0
        sell_fee = sell_gross * 0.01
        expected_gain = sell_gross - sell_fee - (capital - buy_fee)
        self.assertAlmostEqual(trade.net_gain, expected_gain, places=2)
        self.assertAlmostEqual(trade.total_fees, buy_fee + sell_fee, places=2)

    # ------------------------------------------------------------------
    # Slippage only
    # ------------------------------------------------------------------
    def test_slippage_only(self):
        """Slippage moves fill prices; no fee deducted."""
        trade = _run_backtest(
            SlippageOnlyStrategy,
            trading_costs=[
                TradingCost(
                    symbol="BTC",
                    slippage_percentage=1.0,  # 1 % (big for clear effect)
                ),
            ],
        )
        buy_fill = 110.0 * 1.01  # +1 % slippage
        sell_fill = 90.0 * 0.99  # -1 % slippage
        amount = 2000.0 / buy_fill
        expected_gain = (sell_fill - buy_fill) * amount
        self.assertAlmostEqual(trade.open_price, buy_fill, places=4)
        self.assertAlmostEqual(trade.net_gain, expected_gain, places=2)
        self.assertEqual(trade.total_fees, 0)

    # ------------------------------------------------------------------
    # Market-level defaults (no per-symbol TradingCost configured)
    # ------------------------------------------------------------------
    def test_market_level_defaults(self):
        """Fee/slippage set on add_market applies to all symbols."""
        trade = _run_backtest(
            NoCostStrategy, fee_pct=0.5, slippage_pct=0.2
        )
        # Values should differ from the zero-cost baseline
        baseline = _run_backtest(NoCostStrategy)
        self.assertLess(trade.net_gain, baseline.net_gain)
        self.assertGreater(trade.total_fees, 0)
        # open_price should include slippage
        buy_fill = 110.0 * 1.002  # 0.2 %
        self.assertAlmostEqual(trade.open_price, buy_fill, places=2)

    # ------------------------------------------------------------------
    # Symbol-level overrides market-level
    # ------------------------------------------------------------------
    def test_symbol_overrides_market(self):
        """Per-symbol TradingCost should override market defaults."""
        # Study-level trading cost: fee=0.1%, slip=0.5% on BTC.
        # Market defaults: fee=5%, slip=5% (intentionally large).
        trade_symbol = _run_backtest(
            SymbolCostStrategy, fee_pct=5.0, slippage_pct=5.0,
            trading_costs=[
                TradingCost(
                    symbol="BTC",
                    fee_percentage=0.1,
                    slippage_percentage=0.5,
                ),
            ],
        )
        # The symbol-level values should be used, not market-level
        buy_fill = 110.0 * 1.005  # 0.5%, not 5%
        self.assertAlmostEqual(
            trade_symbol.open_price, buy_fill, places=2
        )

    # ------------------------------------------------------------------
    # Orders have fee fields set
    # ------------------------------------------------------------------
    def test_orders_have_fee_fields(self):
        """Buy and sell orders should have order_fee set."""
        trade = _run_backtest(
            SymbolCostStrategy,
            trading_costs=[
                TradingCost(
                    symbol="BTC", fee_percentage=0.1,
                    slippage_percentage=0.5,
                ),
            ],
        )
        buy_orders = [
            o for o in trade.orders if o.order_side == "BUY"
        ]
        sell_orders = [
            o for o in trade.orders if o.order_side == "SELL"
        ]
        self.assertEqual(len(buy_orders), 1)
        self.assertEqual(len(sell_orders), 1)
        self.assertIsNotNone(buy_orders[0].order_fee)
        self.assertGreater(buy_orders[0].order_fee, 0)
        self.assertIsNotNone(sell_orders[0].order_fee)
        self.assertGreater(sell_orders[0].order_fee, 0)

    # ------------------------------------------------------------------
    # TradingCost model unit tests
    # ------------------------------------------------------------------
    def test_trading_cost_resolve_symbol_level(self):
        """resolve() returns symbol-level cost when available."""
        costs = [TradingCost(symbol="BTC", fee_percentage=0.5)]
        tc = TradingCost.resolve("BTC", costs)
        self.assertEqual(tc.fee_percentage, 0.5)

    def test_trading_cost_resolve_market_level(self):
        """resolve() falls back to market-level defaults."""
        from investing_algorithm_framework import PortfolioConfiguration
        pc = PortfolioConfiguration(
            market="TEST", trading_symbol="EUR",
            fee_percentage=0.3, slippage_percentage=0.1
        )
        tc = TradingCost.resolve("ETH", [], pc)
        self.assertEqual(tc.fee_percentage, 0.3)
        self.assertEqual(tc.slippage_percentage, 0.1)

    def test_trading_cost_resolve_zero_fallback(self):
        """resolve() returns zero-cost when nothing configured."""
        tc = TradingCost.resolve("ETH", [])
        self.assertEqual(tc.fee_percentage, 0.0)
        self.assertEqual(tc.slippage_percentage, 0.0)

    def test_buy_fill_price(self):
        tc = TradingCost(slippage_percentage=1.0)
        self.assertAlmostEqual(tc.get_buy_fill_price(100), 101.0)

    def test_sell_fill_price(self):
        tc = TradingCost(slippage_percentage=1.0)
        self.assertAlmostEqual(tc.get_sell_fill_price(100), 99.0)

    def test_get_fee(self):
        tc = TradingCost(fee_percentage=0.5, fee_fixed=1.0)
        # 0.5% of 1000 + 1.0 = 6.0
        self.assertAlmostEqual(tc.get_fee(1000), 6.0)


class TestTradingCostEventBacktest(TestCase):
    """The event engine resolves TradingCost like the vector engine."""

    def _assert_costs_applied(self, trade, fee_pct, slippage_pct):
        # The candles following the 110 and 90 signals both trade at 100.
        amount = 2000.0 / 100.0
        buy_fill = 100.0 * (1 + slippage_pct / 100)
        sell_fill = 100.0 * (1 - slippage_pct / 100)
        buy_fee = amount * buy_fill * fee_pct / 100
        sell_fee = amount * sell_fill * fee_pct / 100
        buy, sell = sorted(trade.orders, key=lambda o: o.order_side)
        self.assertAlmostEqual(trade.open_price, buy_fill, places=4)
        self.assertAlmostEqual(buy.price, buy_fill, places=4)
        self.assertAlmostEqual(sell.price, sell_fill, places=4)
        self.assertAlmostEqual(buy.order_fee, buy_fee, places=4)
        self.assertAlmostEqual(sell.order_fee, sell_fee, places=4)
        self.assertAlmostEqual(
            trade.net_gain,
            amount * (sell_fill - buy_fill) - buy_fee - sell_fee,
            places=4,
        )

    def test_baseline_no_costs(self):
        trade = _run_backtest(
            EventStrategy, engine=BacktestEngine.EVENT_DRIVEN,
        )
        self._assert_costs_applied(trade, fee_pct=0, slippage_pct=0)

    def test_execution_config_trading_costs(self):
        app = create_app()
        trade = _run_backtest(
            EventStrategy, fee_pct=5.0, slippage_pct=5.0,
            trading_costs=[TradingCost(
                symbol="BTC", fee_percentage=0.1, slippage_percentage=0.5,
            )],
            engine=BacktestEngine.EVENT_DRIVEN, app=app,
        )
        # Symbol-level values are used, not the market-level 5%
        self._assert_costs_applied(trade, fee_pct=0.1, slippage_pct=0.5)
        # The audit trail of the default blotter shows the same fills
        fills = {
            t.order_side: t for t in app.get_blotter().get_transactions()
        }
        self.assertEqual({"BUY", "SELL"}, set(fills))
        for order in trade.orders:
            fill = fills[order.order_side]
            self.assertAlmostEqual(fill.price, order.price, places=4)
            self.assertAlmostEqual(
                fill.commission, order.order_fee, places=4
            )

    def test_market_level_defaults(self):
        trade = _run_backtest(
            EventStrategy, fee_pct=0.5, slippage_pct=0.2,
            engine=BacktestEngine.EVENT_DRIVEN,
        )
        self._assert_costs_applied(trade, fee_pct=0.5, slippage_pct=0.2)

    def test_custom_blotter_overrides_trading_costs(self):
        """A blotter set by the user keeps its own models."""
        trade = _run_backtest(
            EventStrategy, fee_pct=5.0, slippage_pct=5.0,
            engine=BacktestEngine.EVENT_DRIVEN,
            blotter=SimulationBlotter(
                slippage_model=PercentageSlippage(0.01),
                commission_model=PercentageCommission(0.002),
            ),
        )
        self._assert_costs_applied(trade, fee_pct=0.2, slippage_pct=1.0)
