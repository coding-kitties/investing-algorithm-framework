# 01 — Trend Following

**Fit:** ✅ Bar-based strategies for the framework's event and vector engines.

All three examples use `ConfluenceScoringStrategy`: PyIndicators computes
causal indicator columns, and explicit entry/exit confluence cards generate
signals through the shared execution pipeline. The strategies remain long-only.

## Strategies

| Folder | Class | Behavior |
| --- | --- | --- |
| `ema_crossover_strategy` | `TrendFollowingStrategy` | Buy a bullish EMA cross, exit a bearish cross. Defaults to 20/50 EMAs on 2-hour candles and 20% position sizing, without additional stops or filters. Evaluation follows the configured `time_frame`; use `time_frame="1d"` for daily EMAs. |
| `rsi_ema_strategy` | `RSIEMAStrategy` | Enter when RSI < 30 and Close > EMA; exit when RSI >= 70 or Close < EMA. Fixed stop/profit rules and 25% position sizing. |
| `trend_pullback` | `TrendPullbackStrategy` | EMA trend plus one-bar recovery setups, MACD/RSI/ATR safety gates, trailing stop, profit target, buy cooldown and 50% exposure cap. |

The RSI/EMA runner uses EMA 10, RSI 21, a 12% profit target and a 6% stop.
The pullback runner uses its class defaults: EMA 8/21, RSI 14, a 3% profit
target, a 2% trailing stop and a three-bar buy cooldown. Both use two-hour
BTC/EUR candles. Percentage parameters use percentage points: `5` means 5%.

## Run

From the repository root with the framework and this folder's dependencies
already installed:

```bash
python -m examples.algorithm_examples.strategies_showcase.01_trend_following.ema_crossover_strategy.backtest
python -m examples.algorithm_examples.strategies_showcase.01_trend_following.rsi_ema_strategy.backtest
python -m examples.algorithm_examples.strategies_showcase.01_trend_following.trend_pullback.backtest
```

Alternatively, enter one of the three strategy folders and run `python
backtest.py`. The shared `requirements.txt` remains in this parent directory.
Each runner fetches/caches real Bitvavo candles for the previous year, prints
the selected run's metrics, and returns a disk-backed `BacktestIndex`.
EMA defaults to vector execution; RSI/EMA and pullback default to event
execution. Failures propagate rather than silently skipping a strategy.

For offline use, configure an app with a local data provider and market, then
pass it to the runner's `main(app=app, daterange=..., engine=...)`.
Both engines are supported; no network access is needed with local candles.

The numeric `01_trend_following` directory is importable via `importlib`:

```python
from importlib import import_module

strategies = import_module(
    "examples.algorithm_examples.strategies_showcase.01_trend_following"
)
strategy = strategies.TrendPullbackStrategy()
```

The layered-equity chart example reuses these exported classes rather than
maintaining duplicate strategy definitions.

## Disclaimer

These are pattern references, not evidence of profitable trading. The RSI/EMA
baseline intentionally trades rarely, and all examples can lose money in
choppy markets. Risk controls do not guarantee a maximum realized loss.
