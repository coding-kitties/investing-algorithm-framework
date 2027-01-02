![QuantRig — modular trading framework. From research to execution.](static/branding/quantrig-ceramic-banner.svg)

<p align="center">
  <a href="https://pypi.org/project/investing-algorithm-framework/"><img src="https://img.shields.io/pypi/v/investing-algorithm-framework?style=flat-square&amp;labelColor=242D43&amp;color=634DCC&amp;label=pypi" alt="PyPI version"></a>
  <a href="https://github.com/coding-kitties/investing-algorithm-framework/actions/workflows/test.yml?query=branch%3Amain"><img src="https://img.shields.io/github/actions/workflow/status/coding-kitties/investing-algorithm-framework/test.yml?branch=main&amp;label=build&amp;style=flat-square&amp;labelColor=242D43" alt="Build status on main"></a>
  <a href="https://pypi.org/project/investing-algorithm-framework/"><img src="https://img.shields.io/badge/python-%3E%3D3.10%2C%3C4.0-634DCC?style=flat-square&amp;labelColor=242D43" alt="Python &gt;=3.10,&lt;4.0"></a>
  <a href="https://opensource.org/licenses/Apache-2.0"><img src="https://img.shields.io/badge/license-Apache_2.0-634DCC?style=flat-square&amp;labelColor=242D43" alt="Apache 2.0 license"></a>
  <a href="https://coding-kitties.github.io/investing-algorithm-framework/"><img src="https://img.shields.io/badge/docs-getting_started-634DCC?style=flat-square&amp;labelColor=242D43" alt="Documentation"></a>
  <a href="https://github.com/coding-kitties/investing-algorithm-framework/stargazers"><img src="https://img.shields.io/github/stars/coding-kitties/investing-algorithm-framework?style=flat-square&amp;labelColor=242D43&amp;color=634DCC&amp;label=stars" alt="GitHub stars"></a>
  <a href="https://finterion.com"><img src="static/integrations/deploy-on-finterion-badge.svg" alt="Deploy on Finterion"></a>
  <a href="https://finterion.com/community/forum"><img src="https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Ffinterion.com%2Fapi%2Fforum-badge.svg&amp;query=%2F%2F%2A%5Blocal-name%28%29%3D%27text%27%20and%20contains%28.%2C%20%27%20members%27%29%5D&amp;label=forum&amp;style=flat-square&amp;labelColor=242D43&amp;color=634DCC" alt="Forum member count"></a>
</p>

# QuantRig

**The open-source foundation for quantitative trading, from signal research to live execution.**

QuantRig is a modular, open-source framework for researching, backtesting, and executing trading strategies in **Python and Rust**.

| Implementation | Language | Repository |
| --- | --- | --- |
| QuantRig | Python | [investing-algorithm-framework](https://github.com/coding-kitties/investing-algorithm-framework) (this repository) |
| QuantRig-rs | Rust | [quantrig-rs](https://github.com/coding-kitties/quantrig-rs) |

Both implementations follow the same design principles, with APIs tailored to each language.
They share a goal of making backtest results portable between Python and Rust through the [Open Backtest Format (OBTF)](#backtest-storage).

**Write your strategy once. Backtest it. Validate it. Trade it.**

- **Research** — Explore trading signals, combine custom indicators, and build strategies using weighted confluence scoring.
- **Backtest** — Evaluate strategy variations with high-performance vectorized backtesting or simulate realistic order execution with event-driven backtesting.
- **Validate** — Assess robustness through walk-forward validation, out-of-sample testing, and Monte Carlo permutation tests.
- **Analyze** — Explore performance across 80+ metrics with interactive dashboards, charts, and detailed backtest reports.
- **Execute** — Deploy the same strategy to paper or live trading with configurable position sizing, risk controls, and execution models.

From a single trading idea to a production trading system, QuantRig gives you control over every step.

> **Previously Investing Algorithm Framework.** QuantRig is the new name as of v9. Legacy references are scheduled for removal in v10. Repository and documentation URLs remain unchanged for now.

> **Note:** The documentation website does not yet reflect all the changes in QuantRig v9. If you need guidance or have questions, please reach out on the [forum](https://finterion.com/community/forum).

[Get started](#getting-started) · [Core capabilities](#core-capabilities) · [Platforms & hosting](#platforms-integrations--hosting) · [Guides & examples](#guides--examples) · [Forum](#join-the-forum)

## Extensions and Plugins

| Extension / Plugin | Description |
| --- | --- |
| [QuantRig-Viz](https://github.com/coding-kitties/quantrig-viz) | Visualization library for QuantRig that provides interactive charts, tables, and dashboards for strategy analysis. |
| [PyIndicators](https://github.com/coding-kitties/pyindicators) | Financial indicator library with native support for Pandas and Polars. |

## Join the Forum

[![Join the Finterion forum — current member count](https://finterion.com/api/forum-badge.svg)](https://finterion.com/community/forum)

**[Join the forum](https://finterion.com/community/forum)** to ask a question,
share a strategy, or start a discussion.

## Sponsors, Infrastructure Partners, and Data Providers

[![Sponsors / Infrastructure partners — Finterion supports QuantRig open-source development.](static/sponsors/finterion-console-credit.png)](https://finterion.com)

[![Become an officially supported data provider. Provide historical or live market data and insights. Get in touch on the forum.](static/sponsors/data-provider-invitation.svg)](https://finterion.com/community/forum)

## Getting started

### Installation

Install QuantRig v9 and [PyIndicators](https://github.com/coding-kitties/pyindicators):

```bash
python -m pip install quantrig pyindicators quantrig-viz
```

### Run your first Python backtest

Backtest BTC/EUR, ETH/EUR, and DOT/EUR over 2025 with a shared €10,000 portfolio.
QuantRig downloads two-hour candles from Bitvavo through CCXT, including
100 warmup candles before the test period. You need internet access but no API keys.

The strategy scores two conditions, worth one point each: the relative strength
index (RSI) and the closing price relative to the exponential moving average (EMA).

- **Required rule (`required_rules`):** EMA(20) must be above EMA(100) for entry.
- **Blocking gate (`gates`):** RSI(14) at or above 70 blocks entry even if both points are earned.
- **Enter** with 25% of the portfolio when the required rule passes, the gate does not block entry, and both scored conditions hold: RSI(14) is above 55 and the close is above EMA(20).
- **Exit** when RSI(14) falls below 45 **or** the close falls below EMA(20).
- **Cool down** after each fill: block new buys for that asset for two bars after a buy or three bars after a sell. Exits and other assets remain unaffected.

<details>
<summary><strong>Show the complete Python backtest example</strong></summary>

Save this as `quickstart.py` and run `python quickstart.py`.

```python
from datetime import datetime, timezone

from pyindicators import ema, rsi
from quantrig import (
    BacktestDateRange, BacktestEngine, BacktestWindow,
    ConfluenceScoreConfig, ConfluenceScoringStrategy, CooldownRule, DataSource,
    IndicatorConfig, IndicatorRule, PositionSize, Schedule, SignalSide,
    Study, TimeUnit, Universe, create_app,
)
from quantrig_viz import backtest_table

ASSETS = ["BTC", "ETH", "DOT"]
SOURCES = {symbol: f"{symbol}_2h" for symbol in ASSETS}


def ema_gaps(data):
    data = ema(data, source_column="Close", period=20, result_column="ema_short")
    data = ema(data, source_column="Close", period=100, result_column="ema_long")
    data["ema_spread"] = data["ema_short"] - data["ema_long"]
    data["close_gap"] = data["Close"] - data["ema_short"]
    return data


class RsiEmaStrategy(ConfluenceScoringStrategy):
    symbols = ASSETS
    schedule = Schedule.every(2, TimeUnit.HOUR)
    data_sources = [
        DataSource(
            identifier=SOURCES[symbol],
            symbol=f"{symbol}/EUR",
            market="BITVAVO",
            data_type="OHLCV",
            time_frame="2h",
            warmup_window=100,
            pandas=True,
        )
        for symbol in ASSETS
    ]
    indicator_configs = [
        IndicatorConfig(
            id="rsi",
            calculate=rsi,
            parameters={"source_column": "Close", "period": 14, "result_column": "rsi"},
            data_source=SOURCES,
            timeframe="2h",
            output_columns=["rsi"],
            minimum_history=15,
            execution="precompute",
        ),
        IndicatorConfig(
            id="ema_gaps",
            calculate=ema_gaps,
            data_source=SOURCES,
            timeframe="2h",
            output_columns=["ema_spread", "close_gap"],
            minimum_history=100,
            execution="precompute",
        ),
    ]
    confluence_cards = [
        ConfluenceScoreConfig(
            id="entry",
            side=SignalSide.OPEN_LONG,
            symbols=ASSETS,
            rules={
                "rsi_above_55": IndicatorRule(
                    indicator_id="rsi", output_column="rsi",
                    comparison="gt", threshold=55,
                    group_weights={"primary": 1},
                ),
                "rsi_overbought": IndicatorRule(
                    indicator_id="rsi", output_column="rsi",
                    comparison="ge", threshold=70,
                ),
                "ema_short_above_ema_long": IndicatorRule(
                    indicator_id="ema_gaps",
                    output_column="ema_spread",
                    comparison="gt",
                    threshold=0,
                ),
                "close_above_ema": IndicatorRule(
                    indicator_id="ema_gaps", output_column="close_gap",
                    comparison="gt", threshold=0,
                    group_weights={"primary": 1},
                ),
            },
            required_rules=["ema_short_above_ema_long"],
            gates=("rsi_overbought",),
            group_thresholds={"primary": 2},  # Both scored conditions must hold.
        ),
        ConfluenceScoreConfig(
            id="exit",
            side=SignalSide.CLOSE_LONG,
            symbols=ASSETS,
            rules={
                "rsi_below_45": IndicatorRule(
                    indicator_id="rsi", output_column="rsi",
                    comparison="lt", threshold=45,
                    group_weights={"primary": 1},
                ),
                "close_below_ema": IndicatorRule(
                    indicator_id="ema_gaps", output_column="close_gap",
                    comparison="lt", threshold=0,
                    group_weights={"primary": 1},
                ),
            },
            group_thresholds={"primary": 1},  # Either condition is enough.
        ),
    ]
    position_sizes = [
        PositionSize(symbol=symbol, percentage_of_portfolio=25)
        for symbol in ASSETS
    ]
    cooldowns = [
        CooldownRule(symbol=symbol, trigger=trigger, blocks="buy", bars=bars)
        for symbol in ASSETS
        for trigger, bars in (("buy", 2), ("sell", 3))
    ]


if __name__ == "__main__":
    app = create_app(name="Quickstart")
    app.add_market(
        market="BITVAVO",
        trading_symbol="EUR",
        initial_balance=10000
    )
    backtest_window = BacktestDateRange(
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 12, 31, 22, tzinfo=timezone.utc),
    )
    study = Study(
        universe=Universe(
            symbols=ASSETS,
            market="BITVAVO",
            trading_symbol="EUR",
        ),
        backtest_windows=[
            BacktestWindow(train_range=backtest_window)
        ],
        engines=[BacktestEngine.EVENT_DRIVEN],
    )
    backtest_index = app.run_backtest(
        strategy=RsiEmaStrategy(), study=study
    )
    table = backtest_table(
        backtests=backtest_index,
        engine="event",
        level="summary",
        precision=2,
    )

    # Print the table
    table.display()
```

</details>

<a id="feature-highlights"></a>
## Core capabilities

### Strategy development

| Capability | Description |
| --- | --- |
| [Confluence scoring strategies](#3-confluence-scoring-declare-indicators-and-decisions) | Define entry and exit rules with [scoring cards](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/confluence-cards) that combine weighted evidence, required conditions, vetoes, and score thresholds. |
| [Strategy definitions](#strategy-definition) | Combine custom indicators and multiple data streams with position sizing and risk rules. |
| [Cross-sectional pipelines](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/pipelines) | Filter, rank, and score assets across an investment universe at each strategy iteration. |
| [Long and short strategies](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/orders) | Set independent entry and exit conditions for long and short positions. |

### Backtesting and validation

| Capability | Description |
| --- | --- |
| [Open Backtest Format (OBTF)](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/open-backtest-format) | Save and share study definitions, execution settings, and results from both engines in portable, versioned `.obtf` bundles. |
| [Vectorized backtesting](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/vector-backtesting) | Evaluate signals across historical data and compare strategy variants using Polars. |
| [Event-driven backtesting](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/event-backtesting) | Simulate orders, fills, trading costs, and portfolio changes bar by bar. |
| [Studies](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/studies) | Define the market universe, training and test windows, backtest engines, and starting capital for each experiment. |
| [Run configuration](#backtesting) | Set the number of parallel workers, memory limits, and where to save results without changing the study. |
| [Execution costs](https://coding-kitties.github.io/investing-algorithm-framework/Risk%20Rules/trading-cost) | Model commissions and slippage using fixed, percentage, basis-point, or volume-based assumptions. |
| [Strategy and parameter optimization](docusaurus/docs/Advanced%20Concepts/backtest-optimization.md) | Plug in your own optimizer to select strategies or parameter combinations to backtest, set an evaluation budget, and resume saved searches. |
| [Walk-forward and out-of-sample validation](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/studies) | Compare rolling and anchored windows, then test on held-out periods or assets. |
| [Monte Carlo testing](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/permutation-testing) | Measure how often a strategy matches or beats its observed performance on randomized market paths. |
| [Fast backtest indexing and filtering](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/backtest-storage) | Use the built-in index to filter and rank thousands of backtests by performance metrics without opening individual `.obtf` files. |

### Analytics and research

| Capability | Description |
| --- | --- |
| [Performance analytics](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/metrics) | Compare strategies across 80+ metrics, including risk-adjusted returns, drawdowns, and recovery times. |
| [Interactive reports](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/backtest-reports) | Explore equity curves, inspect individual trades, and export a self-contained HTML dashboard. |

### Execution and risk management

| Capability | Description |
| --- | --- |
| [Position management](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/position-modes) | Net positions by symbol or manage long and short positions independently. |
| [Risk controls](https://coding-kitties.github.io/investing-algorithm-framework/Risk%20Rules/overview) | Configure position sizes, scaling, exposure limits, stop losses, and take profits. |
| [Signal cooldowns](https://coding-kitties.github.io/investing-algorithm-framework/Risk%20Rules/cooldown-rule) | After an order fills, block new buy or sell signals for a set number of bars per symbol or across the portfolio. |
| [Paper and live trading](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/portfolio-configuration) | Run the same strategy with simulated or real funds. Configure markets, balances, and credentials separately. |

### Infrastructure and integrations

| Capability | Description |
| --- | --- |
| [Deployment](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/deployment) | Run locally, self-host with Docker, deploy to AWS Lambda or Azure Functions, or publish through managed hosting on Finterion. |
| [Extensibility](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/custom-data-providers) | Add custom data providers, order executors, storage adapters, metrics, and optimizers. |
| [Built-in MCP server](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/mcp-server) | Connect AI tools to query backtests, compare strategies, inspect trades, and manage research notes. |
| [Finterion](https://finterion.com) | Managed hosting for analytics, strategy releases, paper or live deployment, monitoring, and distribution through the integration plugin. |

<a id="integrations--ecosystem"></a>
## Platforms, integrations & hosting

You can run QuantRig strategies on your own infrastructure, deploy them to a serverless platform, or use managed hosting on Finterion.

| Platform or hosting option | How it fits |
| --- | --- |
| Local / self-hosted | Run research, backtests, dashboards, and paper or live strategies on your own machine or infrastructure, including Docker. |
| AWS Lambda | Scaffold a serverless application with `quantrig init --type aws_lambda`. |
| Azure Functions | Scaffold a serverless application with `quantrig init --type azure_function`. |
| [Finterion](https://finterion.com) | Infrastructure for hosting, analytics, strategy releases, paper or live deployment, monitoring, and marketplace distribution. |

### Finterion - quantitative trading infrastructure

[![Explore Finterion: Research signals, backtest at scale, manage releases, deploy strategies, and monitor live trading.](static/integrations/finterion-workflow.svg)](https://finterion.com)

[Finterion](https://finterion.com) is a quantitative trading platform for
researching, running, and sharing trading strategies. Explore signals, compare
backtest results, and track strategy versions. When you're ready, publish a
release on the marketplace or use managed hosting to deploy and monitor your
strategy in paper or live trading.

| Finterion capabilities | What you can do |
| --- | --- |
| Signal research | Design experiments with millions of signal combinations and use confluence scoring to shortlist the most promising ones for backtesting. |
| Backtesting | Run batches of vectorized and event-driven backtests in parallel on Finterion's compute infrastructure. |
| Backtesting analytics | Analyze results from Finterion runs or uploaded `.obtf` files and compare strategy performance across experiments. |
| Strategy versioning | Create named releases from immutable source versions and trace each deployment back to its code. |
| Managed hosting & monitoring | Run paper or live strategies on Finterion and monitor orders, trades, and execution activity. |
| Publishing & marketplace | Share your research and distribute QuantRig strategies through the Finterion marketplace. |

## Guides & examples

Expand a guide for implementation details, code examples, and execution-mode
limitations. Start with **Strategy Definition** for the recommended confluence
scoring approach.

[Strategy definition](#strategy-definition) · [Backtesting](#backtesting) · [Storage](#backtest-storage) · [Portfolio & credentials](#portfolio-and-credentials-management) · [Position modes](#position-modes) · [Pipelines](#pipelines) · [Monte Carlo](#monte-carlo-testing)

<a id="strategy-definition"></a>
<details>
<summary><strong>Strategy Definition</strong></summary>
<br>

There are three ways to define a strategy. Use `TradingStrategy` for direct
orders or custom signals, or use its `ConfluenceScoringStrategy` subclass for
declarative, indicator-driven decisions. All three approaches require you to
declare your data and schedule. They differ in how much trading logic you
manage yourself.

> **Recommended: start with `ConfluenceScoringStrategy`.** We recommend it over
> the other two approaches because it:
> - Provides both event and vector signal hooks, avoiding duplicated signal logic.
> - Keeps indicator calculations, scoring rules, and thresholds declarative.
> - Records explainable decision traces in event mode.
> - Uses the shared sizing, risk, execution, and cooldown pipeline.
>
> Use custom signals or direct orders as escape hatches when your strategy needs
> behavior that the declarative API cannot express.

| Style | Define | Execution modes |
| --- | --- | --- |
| **Direct orders** | Override `run_strategy` and place orders through `Context`. | Event backtests, paper, and live trading |
| **Custom signals** | Implement `generate_signals` and `generate_signal_series`; let the framework size and execute orders. | Both backtest engines, paper, and live trading |
| **Confluence scoring (recommended)** | Subclass `ConfluenceScoringStrategy` and declare indicators and scored entry/exit cards. | Both backtest engines, paper, and live trading |

### 1. Direct orders: control the event loop

> **No vector backtesting:** this approach supports event-driven backtests,
> paper trading, and live trading only. If you need vector backtesting, use
> custom signals or confluence cards as described below.

Use `run_strategy` when you need direct control over order conditions, sizing,
and routing. This replaces the default signal-processing pipeline: declaring
strategy risk rules alone does not apply that pipeline to your custom orders.

```python
from quantrig import DataSource, OrderSide, Schedule, TimeUnit, TradingStrategy



class DirectOrderStrategy(TradingStrategy):
  schedule = Schedule.every(2, TimeUnit.HOUR)
  symbols = ["BTC"]
  data_sources = [DataSource(
    identifier="BTC_ohlcv", symbol="BTC/EUR", data_type="OHLCV", time_frame="2h",
    market="BITVAVO", pandas=True, warmup_window=30,
  )]

  def run_strategy(self, context, data):
    frame = data["BTC_ohlcv"]
    price = float(frame["Close"].iloc[-1])
    average = float(frame["Close"].rolling(20).mean().iloc[-1])

    if price > average and not context.has_position("BTC"):
      context.create_limit_order(
        target_symbol="BTC", price=price, order_side=OrderSide.BUY,
        percentage_of_portfolio=20,
      )
    elif price < average and context.has_position("BTC"):
      context.create_limit_order(
        target_symbol="BTC", price=price, order_side=OrderSide.SELL,
        percentage_of_position=100,
      )
```

The vector engine does not call `run_strategy`. For vector backtesting, express
the strategy as signal series instead.

### 2. Custom signals: share logic across both engines

Emit trading intent rather than orders. The framework applies its normal
conflict resolution, sizing, risk, execution, and cooldown phases.

```python
from quantrig import DataSource, PositionSize, Schedule, \
    SignalSide, TimeUnit, TradingStrategy, \
    signal_series_from_column, signals_from_column



class MovingAverageSignalStrategy(TradingStrategy):
  schedule = Schedule.every(2, TimeUnit.HOUR)
  symbols = ["BTC"]
  data_sources = [DataSource(
    identifier="BTC_ohlcv", symbol="BTC/EUR", data_type="OHLCV", time_frame="2h",
    market="BITVAVO", pandas=True, warmup_window=30,
  )]
  position_sizes = [PositionSize(symbol="BTC", percentage_of_portfolio=20)]

  def _with_signals(self, data):
    frame = data["BTC_ohlcv"].copy()
    average = frame["Close"].rolling(20).mean()
    frame["open_long"] = frame["Close"] > average
    frame["close_long"] = frame["Close"] < average
    return frame

  def generate_signals(self, context, data):
    frame = self._with_signals(data)
    yield from signals_from_column(
      frame, "open_long", side=SignalSide.OPEN_LONG, symbol="BTC",
    )
    yield from signals_from_column(
      frame, "close_long", side=SignalSide.CLOSE_LONG, symbol="BTC",
    )

  def generate_signal_series(self, data):
    frame = self._with_signals(data)
    yield signal_series_from_column(
      frame, "open_long", side=SignalSide.OPEN_LONG, symbol="BTC",
    )
    yield signal_series_from_column(
      frame, "close_long", side=SignalSide.CLOSE_LONG, symbol="BTC",
    )
```

`generate_signals` evaluates the latest bar for event backtests, paper trading,
and live trading. `generate_signal_series` evaluates the full window for vector
backtests. To support both engines, implement both methods and share the
indicator logic between them to keep their decisions consistent.

### 3. Confluence scoring: declare indicators and decisions

Inherit from `ConfluenceScoringStrategy` and declare `indicator_configs` plus
`confluence_cards`. The base class calculates the indicators and supplies both
signal hooks: no custom `prepare_signal_data`, `generate_signals`, or
`generate_signal_series` is needed.

This example uses `pyindicators` (`pip install pyindicators`). Pass its indicator
function as `calculate`, and declare the parameters and output columns explicitly.
Precomputation is appropriate here because RSI uses only present and past data.

```python
from pyindicators import rsi

from quantrig import (
    ConfluenceScoringStrategy, ConfluenceScoreConfig, CooldownRule,
    DataSource, IndicatorConfig, IndicatorRule, PositionSize, Schedule,
    SignalSide, StopLossRule, TakeProfitRule, TimeUnit,
)


class RSIConfluenceStrategy(ConfluenceScoringStrategy):
  schedule = Schedule.every(2, TimeUnit.HOUR)
  symbols = ["BTC"]
  data_sources = [
    DataSource(
      identifier="BTC_ohlcv",
      symbol="BTC/EUR",
      data_type="OHLCV",
      time_frame="2h",
      market="BITVAVO",
      pandas=True,
      warmup_window=100,
    )
  ]

  indicator_configs = [
    IndicatorConfig(
      id="rsi",
      calculate=rsi,
      timeframe="2h",
      data_source="BTC_ohlcv",
      parameters={
        "source_column": "Close", "period": 14, "result_column": "rsi",
      },
      output_columns=["rsi"],
      minimum_history=15,
      history="continuous",
      execution="precompute",
    ),
  ]
  confluence_cards = [
    ConfluenceScoreConfig(
      id=name,
      side=side,
      symbols=["BTC"],
      rules={"rsi_threshold": IndicatorRule(
        indicator_id="rsi",
        output_column="rsi",
        threshold=threshold,
        comparison=comparison,
        group_weights={"primary": 1},
        lookback_period=1,
      )},
      group_aggregation={"primary": "sum"},
      group_thresholds={"primary": 1},
    )
    for name, side, threshold, comparison in (
      ("long_entry", SignalSide.OPEN_LONG, 30, "le"),
      ("long_exit", SignalSide.CLOSE_LONG, 70, "ge"),
      ("short_entry", SignalSide.OPEN_SHORT, 70, "ge"),
      ("short_exit", SignalSide.CLOSE_SHORT, 30, "le"),
    )
  ]

  position_sizes = [PositionSize(symbol="BTC", percentage_of_portfolio=20)]
  stop_losses = [
    StopLossRule(
      symbol="BTC",
      percentage_threshold=5,
      sell_percentage=100,
    )
  ]
  take_profits = [
    TakeProfitRule(
      symbol="BTC",
      percentage_threshold=10,
      sell_percentage=100,
    )
  ]
  cooldowns = [CooldownRule(trigger="any", blocks="any", bars=2)]
```

The framework evaluates each card's explicit `side` and score threshold, then
routes qualifying signals through the same sizing, risk, execution, and cooldown
pipeline as custom signals. Event mode also records decision traces. The four
cards above define when to open and close long and short positions.

See the [declarative confluence strategy example](examples/framework_features/two_hour_confluence_strategy.py)
for callable indicators, staged scale-ins, and execution-engine limitations.

Fees and slippage belong to the portfolio or backtest study because they describe
a venue or scenario rather than signal logic.

See the [strategy guide](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/strategies),
the [basic example](docusaurus/docs/Getting%20Started/strategies.md#basic-strategy-structure),
and the [strategy showcase](examples/algorithm_examples/strategies_showcase/README.md).

</details>

<a id="backtesting"></a>
<details>
<summary><strong>Backtesting</strong></summary>
<br>

Backtests use a `Study` to describe the experiment and a
`BacktestRunConfiguration` to control execution and persistence.

```python
from quantrig import BacktestRunConfiguration

results = app.run_backtests(
    strategies=strategies,
    study=training_study,
    run_configuration=BacktestRunConfiguration(
        backtest_storage_directory="./my-backtests",
        n_workers=8,
        memory_budget_mb=16_384,
        min_available_memory_mb=4_096,
    ),
)

print(results.df)
```

Both engines return a disk-backed `BacktestIndex`. Use the index for scalar
filtering and ranking, then load selected full results with
`results.iter_backtests()` or `results.load_backtests()`.

### Vector Backtesting

The Polars-powered vector engine evaluates signal series in bulk. Use it for
rapid signal research, parameter sweeps, large candidate sets, and early-stage
filtering before running more expensive simulations.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/features/vector-backtest-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="static/features/vector-backtest-light.svg">
    <img src="static/features/vector-backtest-dark.svg" alt="Vector backtest engine" style="max-width: 100%;">
  </picture>
</p>

### Event-Driven Backtesting

The event engine processes market data bar by bar through the same strategy and
order path used in live trading. Use it to validate execution behavior, fills,
costs, portfolio changes, and interactions between strategies.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/features/event-backtest-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="static/features/event-backtest-light.svg">
    <img src="static/features/event-backtest-dark.svg" alt="Event-driven backtest engine" style="max-width: 100%;">
  </picture>
</p>

### Robustness Studies

`Study`, `Universe`, and `BacktestWindow` support single-window tests, rolling
windows, anchored windows, holdouts, walk-forward k-fold validation, and
out-of-sample testing across time periods or universes. Execution assumptions
are captured with each study so results remain reproducible.

See the [vector backtesting guide](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/vector-backtesting),
the [event backtesting guide](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/event-backtesting),
and the [tutorial notebooks](examples/tutorial/README.md).

</details>

<a id="backtest-storage"></a>
<details>
<summary><strong>Backtest Storage</strong></summary>
<br>

Each algorithm is stored as a versioned `.obtf` bundle using the
[Open Backtest Format](https://github.com/Quant-Commons/Open-Backtest-Format).
A bundle can contain studies, universes, windows, vector and event runs,
summaries, metrics, trades, orders, positions, snapshots, execution assumptions,
and Monte Carlo results.

The storage layer scales from local research to large result collections:

| Tier | Purpose |
| --- | --- |
| SQLite index | Rank and filter scalar metrics across 10,000+ results without decoding bundles |
| `BacktestStore` | Swap flat `LocalDirStore` and partitioned `LocalTieredStore` layouts |
| OHLCV chunks | Deduplicate content-addressed market data shared by multiple bundles |

```bash
iaf index ./my-backtests/
iaf rank ./my-backtests/ --by sharpe_ratio \
  --where "summary_number_of_trades > 50" -n 20
iaf list ./my-backtests/ --sort calmar_ratio --json
iaf migrate-store --from local-dir --src ./my-backtests/ \
  --to local-tiered --dst ./tiered/
```

See the [storage layer example](examples/storage_layer_demo/README.md).

</details>

<a id="deployment"></a>
<details>
<summary><strong>Deployment</strong></summary>
<br>

The same strategy can run locally, in a container, as a web service, or in a
serverless function. Portfolio state, orders, trades, and positions can persist
across runs.

### Live Trading

Connect to supported exchanges through CCXT or implement an `OrderExecutor` for
a broker, FIX gateway, or custom venue. Live mode evaluates schedules, loads
market data, creates orders, and maintains portfolio state continuously.

### Paper Trading

Paper trading exercises the live strategy path without sending real orders.
Use it after event-driven validation to verify schedules, data feeds, credentials,
and operational behavior in current market conditions.

### Self-Hosted and Serverless

Run the application on your own machine or infrastructure, package it in Docker,
or scaffold AWS Lambda and Azure Functions projects from the CLI:

```bash
pip install quantrig
quantrig init
quantrig init --type aws_lambda
quantrig init --type azure_function
```

See the [deployment guide](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/deployment)
for setup details, or [Platforms & hosting](#platforms-integrations--hosting)
for optional hosted integrations.

</details>

<a id="portfolio-and-credentials-management"></a>
<details>
<summary><strong>Portfolio and Credentials Management</strong></summary>
<br>

`app.add_market()` configures a portfolio and its market credentials together.
Set the trading currency, starting balance, fees, slippage, position mode, and
paper-trading behavior in one place:

```python
app.add_market(
  market="BITVAVO",
  trading_symbol="EUR",
  initial_balance=10_000,
  fee_percentage=0.1,
  paper_trading=True,
)
```

Keep secrets outside source code with market-scoped environment variables:

```bash
BITVAVO_API_KEY=<your-api-key>
BITVAVO_SECRET_KEY=<your-api-secret>
```

Explicit credentials from a secret manager can be registered with
`MarketCredential`. Deployment-level `BITVAVO_OVERRIDE_*` variables can enforce
credentials, paper mode, and managed balance regardless of values supplied by
the application.

Portfolio state, orders, positions, and trades persist across runs. Optional
portfolio synchronization reconciles broker balances and supports recurring or
one-off deposit schedules. Local paper trading requires no real credentials.

See [Portfolio Configuration](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/portfolio-configuration),
[Credential Management](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/credentials),
and [Portfolio Synchronization](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/portfolio-sync).

</details>

<a id="dashboard"></a>
<details>
<summary><strong>Dashboard</strong></summary>
<br>

`BacktestReport` creates a self-contained interactive HTML dashboard. Compare
strategies, inspect equity and drawdown curves, review trades, analyze monthly
and yearly returns, check window coverage, and add research notes without
running a separate server.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/features/dashboard-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="static/features/dashboard-light.svg">
    <img src="static/features/dashboard-dark.svg" alt="Backtest analysis dashboard" style="max-width: 100%;">
  </picture>
</p>

```python
from quantrig import BacktestReport

# Materialize only the selected results when working with a large index.
BacktestReport(
    backtests=results.load_backtests(workers=1),
).save("backtest-report.html")

# Or reopen a directory of persisted bundles later.
BacktestReport.open(
    directory_path="./my-backtests/",
    workers=-1,
    show_progress=True,
).save("backtest-report.html")
```

The built-in MCP server lets compatible AI tools query stored backtests, compare
strategies, inspect trades, and work with report notes through
`quantrig mcp`.

See the [report guide](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/backtest-reports)
and [MCP server guide](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/mcp-server).

</details>

<a id="advanced-features"></a>
<details>
<summary><strong>Advanced Features</strong></summary>
<br>

- **Backtest optimization:** plug in an ask/tell `StrategyOptimizer`, budget candidate evaluations, and resume saved search state.
- **Long and short trading:** use open/close signals for either side with fill-based P&L and collateral handling.
- **Cross-sectional pipelines:** rank, filter, and score a universe of symbols on each iteration.
- **Confluence cards:** combine primary conditions, weighted evidence, requirements, vetoes, and score thresholds.
- **Decision traces:** retain indicator values, rule outcomes, and scores for signals and no-op decisions.
- **Risk rules:** configure position sizing, exposure limits, scaling, stop losses, take profits, and signal cooldowns.
- **Execution models:** use percentage, fixed, basis-point, or volume-aware commission and slippage models.
- **Monte Carlo testing:** estimate whether performance could plausibly occur by chance.
- **Metrics and benchmarks:** analyze CAGR, Sharpe, Sortino, Calmar, VaR/CVaR, drawdown, recovery, and benchmark-relative performance.
- **External data and custom variables:** load cached CSV, JSON, or Parquet data and record strategy-specific values.
- **Portfolio synchronization:** model recurring or one-off deposits and reconcile live balances with a broker.
- **Bounded execution:** control workers, memory admission, checkpoints, progress, and failure handling for large sweeps.

See the [advanced concepts documentation](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/)
and [backtest optimization guide](docusaurus/docs/Advanced%20Concepts/backtest-optimization.md).

</details>

<a id="position-modes"></a>
<details>
<summary><strong>Position Modes: NETTING vs. HEDGE</strong></summary>
<br>

Portfolios use `PositionMode.NETTING` by default, so you cannot hold both
long and short positions for the same symbol. Enable `PositionMode.HEDGE` to
maintain independent long and short legs for the same symbol, each with its own
entry, scaling, stop-loss, take-profit, cooldown, and P&L.

```python
from quantrig import PositionMode

app.add_market(
  market="BITVAVO",
  trading_symbol="EUR",
  initial_balance=10_000,
  position_mode=PositionMode.HEDGE,
)
```

Both backtest engines support `OPEN_LONG`, `CLOSE_LONG`, `OPEN_SHORT`, and
`CLOSE_SHORT` independently in HEDGE mode. In NETTING mode,
`flip_on_opposite_signal=True` can close the current direction and open the
opposite direction on the same bar.

Live HEDGE trading requires an `OrderExecutor` and a `PortfolioProvider` that
explicitly support it. The built-in CCXT adapters support NETTING only, so use
custom HEDGE-capable adapters for live execution.

See [Position Modes: NETTING vs. HEDGE](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/position-modes).

</details>

<a id="pipelines"></a>
<details>
<summary><strong>Pipelines</strong></summary>
<br>

Pipelines compute factors across many symbols in one pass and return a tidy
cross-sectional table on each strategy iteration. Use them to define a tradeable
universe, rank candidates, normalize factors, and construct multi-factor or
risk-neutral signals without manually looping over symbols.

```python
from quantrig import AverageDollarVolume, Pipeline, Returns


class MomentumScreener(Pipeline):
  dollar_volume = AverageDollarVolume(window=30)
  momentum = Returns(window=30)

  universe = dollar_volume.top(100)
  alpha = momentum.rank(mask=universe)


class MomentumStrategy(TradingStrategy):
  pipelines = [MomentumScreener]

  def generate_signals(self, context, data):
    candidates = data["MomentumScreener"]
    leaders = candidates.sort("alpha", descending=True).head(10)
    # Yield Signal objects for the selected symbols.
    ...
```

Built-in factors include returns, liquidity, moving averages, RSI, volatility,
cross-sectional means, rolling beta, and neutralization. Factors compose with
arithmetic, ranking, filtering, z-scoring, demeaning, winsorization, and grouped
transforms.

See the [Pipelines guide](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/pipelines),
[event backtest integration](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/pipelines-event-backtest),
[vector backtest integration](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/pipelines-vector-backtest),
and [live integration](https://coding-kitties.github.io/investing-algorithm-framework/Advanced%20Concepts/pipelines-live).

</details>

<a id="monte-carlo-testing"></a>
<details>
<summary><strong>Monte Carlo Testing</strong></summary>
<br>

Monte Carlo permutation testing helps distinguish a strategy's observed edge
from results that randomized market paths could produce by chance. The framework
runs the strategy on its original OHLCV data, creates randomized permutations,
reruns the same strategy on each permutation, and compares the real metrics with
the resulting null distributions.

Use `app.run_monte_carlo_test(...)` with a strategy, a `BacktestDateRange`, and
the desired number of permutations. The returned `BacktestMonteCarloTest`
contains the real metrics, metrics from every permuted run, the original and
permuted datasets, and p-values for metrics including:

- CAGR, Sharpe, Sortino, and Calmar ratios
- Profit factor, win rate, and win/loss ratio
- Annual volatility and maximum drawdown
- Average monthly return

Lower p-values indicate that fewer randomized runs matched or exceeded the
observed result. They are evidence about statistical significance, not proof of
future profitability. Use enough permutations for the precision you need and
combine the result with out-of-sample and walk-forward validation.

See the [tutorial notebooks](examples/tutorial/README.md) for the robustness
analysis workflow.

</details>

<a id="plugins-and-supported-libraries"></a>
<details>
<summary><strong>Plugins and Supported Libraries</strong></summary>
<br>

| Integration | Purpose |
| --- | --- |
| [PyIndicators](https://github.com/coding-kitties/PyIndicators) | Technical indicators including EMA, RSI, and MACD |
| [Finterion plugin](https://github.com/Finterion/finterion-investing-algorithm-framework-plugin) | Publish and operate strategies on Finterion |
| [CCXT](https://github.com/ccxt/ccxt) | Exchange market data and live order execution |
| Pandas and Polars | Native tabular inputs for strategy and backtest workflows |
| Yahoo Finance | Optional stock, ETF, index, forex, and crypto market data |
| AWS and Azure | Optional state storage and serverless deployment integrations |

Custom data providers, order executors, storage adapters, strategies, metrics,
and optimizers can be added without replacing the core workflow.

</details>

## Development & Contributing

[![Build the next chapter of QuantRig. Explore the GitHub project boards and find a way to contribute.](static/community/quantrig-contribute.svg)](https://github.com/coding-kitties/investing-algorithm-framework/projects)

### What we're working on

Follow the GitHub project boards for tracked work and its latest status.
Open a card for context, then join the discussion before starting a larger change.

**[Planned features](https://github.com/orgs/coding-kitties/projects/3)** · **[Bug tracking](https://github.com/orgs/coding-kitties/projects/5)** · [Source repository](https://github.com/coding-kitties/investing-algorithm-framework)

### Find your way in

| Contribution | Start here |
| --- | --- |
| **Fix a bug** | Check the [Bugs board](https://github.com/orgs/coding-kitties/projects/5), or [report a reproducible issue](https://github.com/coding-kitties/investing-algorithm-framework/issues/new). |
| **Build a feature** | Explore [planned features](https://github.com/orgs/coding-kitties/projects/3) and discuss the approach on the linked issue. |
| **Improve the docs** | Follow the [contributing guide](https://coding-kitties.github.io/investing-algorithm-framework/Contributing%20Guide/contributing) to help with explanations, examples, and tutorials. |
| **Share an idea** | [Open an issue](https://github.com/coding-kitties/investing-algorithm-framework/issues/new) with your use case, or [talk it through on the forum](https://finterion.com/community/forum). |

### From idea to pull request

Fork the repository, agree on the scope in an issue, and make a focused change
with relevant tests and documentation. Link the issue in your pull request and
use the contributing guide for the full setup and review workflow.

Contributions are welcome. Open an issue, choose an existing one, or submit a
pull request against the `dev` branch.

```bash
git clone https://github.com/coding-kitties/investing-algorithm-framework.git quantrig
cd quantrig
poetry install
python -m unittest discover -s tests
```

- [Open an issue](https://github.com/coding-kitties/investing-algorithm-framework/issues/new)
- [Contributing guide](https://coding-kitties.github.io/investing-algorithm-framework/Contributing%20Guide/contributing)
- [Architecture references](docs/architecture/README.md)

## Resources

- [Documentation](https://coding-kitties.github.io/investing-algorithm-framework/)
- [Quick start](https://coding-kitties.github.io/investing-algorithm-framework/Getting%20Started/installation)
- [Tutorial notebooks](examples/tutorial/README.md)
- [Strategy showcase](examples/algorithm_examples/strategies_showcase/README.md)

## Risk Disclaimer

Do not risk money you cannot afford to lose. Backtests and paper trading cannot
guarantee future performance. Validate strategy behavior, execution assumptions,
stored results, and operational safeguards before trading with real funds. The
project and its contributors assume no responsibility for investment results.

## Acknowledgements

Thank you to everyone who has contributed code, documentation, testing, ideas,
and feedback. See [AUTHORS.md](AUTHORS.md) for the contributor list.
