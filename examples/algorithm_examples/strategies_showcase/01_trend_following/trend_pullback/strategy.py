"""Trend/recovery confluence with volatility and execution-risk gates."""

import pandas as pd
from pyindicators import atr, bollinger_bands, ema, macd, rsi

from investing_algorithm_framework import (
    ConfluenceScoreConfig, ConfluenceScoringStrategy, CooldownRule, DataSource,
    ExposureRule, IndicatorConfig, IndicatorRule, PositionSize, Schedule,
    SignalSide, StopLossRule, TakeProfitRule, TimeUnit,
)


class TrendPullbackStrategy(ConfluenceScoringStrategy):
    """Long-only trend and recovery entries with independent safety gates.

    Entry requires ALL of these groups:
        trend: fast EMA > slow EMA;
        setup: an EMA bullish turn, MACD histogram bullish turn, RSI recovery
            through the configured level, OR re-entry above the lower
            Bollinger band;
        safety: positive MACD histogram, RSI < 70, AND ATR/Close below the
            configured maximum percentage.

    Setup flags last one candle, rather than buying on every bullish bar.
    Exit requires RSI >= 70 OR negative MACD histogram OR a bearish EMA
    trend. Entry safety conditions make entry and exit signals disjoint.
    A trailing stop, fixed profit target, buy-only cooldown and 50% total
    exposure cap complement signal exits. No shorting is assumed on Bitvavo.

    Faster indicators and smaller profit targets generally turn over more
    often than the baseline, but actual trade counts depend on market data.
    All percentage arguments are percentage points, not fractions.
    """

    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]

    def __init__(
        self,
        fast_ema_period: int = 8,
        slow_ema_period: int = 21,
        rsi_period: int = 14,
        take_profit_percentage: float = 3,
        stop_loss_percentage: float = 2,
        rsi_recovery_level: float = 50,
        max_atr_percentage: float = 4,
        cooldown_bars: int = 3,
    ):
        if not 0 < fast_ema_period < slow_ema_period:
            raise ValueError("EMA periods must satisfy 0 < fast < slow.")
        if not 0 < rsi_recovery_level < 70:
            raise ValueError("RSI recovery level must be between 0 and 70.")
        if max_atr_percentage <= 0:
            raise ValueError("Maximum ATR percentage must be positive.")
        self.fast_ema_period = fast_ema_period
        self.slow_ema_period = slow_ema_period
        self.rsi_period = rsi_period
        self.rsi_recovery_level = rsi_recovery_level
        warmup = max(slow_ema_period, rsi_period + 1, 26 + 9, 20) + 1
        rules = {
            "uptrend": IndicatorRule(
                indicator_id="technical", output_column="ema_spread",
                threshold=0, comparison="gt", group_weights={"trend": 1},
            ),
            "positive_momentum": IndicatorRule(
                indicator_id="technical", output_column="macd_histogram",
                threshold=0, comparison="gt", group_weights={"safety": 1},
            ),
            "not_overbought": IndicatorRule(
                indicator_id="technical", output_column="rsi",
                threshold=70, comparison="lt", group_weights={"safety": 1},
            ),
            "normal_volatility": IndicatorRule(
                indicator_id="technical", output_column="atr_percent",
                threshold=max_atr_percentage, comparison="le",
                group_weights={"safety": 1},
            ),
        }
        rules.update({
            name: IndicatorRule(
                indicator_id="technical", output_column=name,
                threshold=0, comparison="gt", group_weights={"setup": 1},
            )
            for name in (
                "trend_turn", "macd_turn", "rsi_recovery",
                "band_reentry",
            )
        })
        super().__init__(
            algorithm_id=(
                f"Trend-EMA{fast_ema_period}-{slow_ema_period}"
                f"-RSI{rsi_period}-TP{take_profit_percentage}"
                f"-SL{stop_loss_percentage}"
            ),
            data_sources=[
                DataSource(
                    identifier="btc_2h", symbol="BTC/EUR", market="BITVAVO",
                    data_type="OHLCV", time_frame="2h",
                    warmup_window=warmup, pandas=True,
                ),
            ],
            indicator_configs=[
                IndicatorConfig(
                    id="technical", calculate=self.calculate_indicators,
                    data_source="btc_2h", timeframe="2h",
                    output_columns=[
                        "ema_spread", "macd_histogram", "rsi", "atr_percent",
                        "trend_turn", "macd_turn", "rsi_recovery",
                        "band_reentry",
                    ],
                    minimum_history=warmup, execution="precompute",
                ),
            ],
            confluence_cards=[
                ConfluenceScoreConfig(
                    id="long_entry", side=SignalSide.OPEN_LONG,
                    symbols=["BTC"], rules=rules,
                    group_thresholds={"trend": 1, "setup": 1, "safety": 3},
                ),
                ConfluenceScoreConfig(
                    id="long_exit", side=SignalSide.CLOSE_LONG,
                    symbols=["BTC"],
                    rules={
                        name: IndicatorRule(
                            indicator_id="technical", output_column=column,
                            threshold=threshold, comparison=comparison,
                            group_weights={"exit": 1},
                        )
                        for name, column, threshold, comparison in (
                            ("overbought", "rsi", 70, "ge"),
                            ("bearish_momentum", "macd_histogram", 0, "lt"),
                            ("downtrend", "ema_spread", 0, "lt"),
                        )
                    },
                    group_thresholds={"exit": 1},
                ),
            ],
            position_sizes=[
                PositionSize(symbol="BTC", percentage_of_portfolio=25),
            ],
            exposure_rule=ExposureRule(max_portfolio_percentage=50),
            stop_losses=[
                StopLossRule(
                    symbol="BTC", percentage_threshold=stop_loss_percentage,
                    sell_percentage=100, trailing=True,
                ),
            ],
            take_profits=[
                TakeProfitRule(
                    symbol="BTC", percentage_threshold=take_profit_percentage,
                    sell_percentage=100, trailing=False,
                ),
            ],
            cooldowns=[
                CooldownRule(
                    symbol="BTC", trigger="buy", blocks="buy",
                    bars=cooldown_bars,
                ),
            ],
        )
        self.set_parameters({
            "fast_ema_period": fast_ema_period,
            "slow_ema_period": slow_ema_period,
            "rsi_period": rsi_period,
            "take_profit_percentage": take_profit_percentage,
            "stop_loss_percentage": stop_loss_percentage,
            "rsi_recovery_level": rsi_recovery_level,
            "max_atr_percentage": max_atr_percentage,
            "cooldown_bars": cooldown_bars,
        })

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """Compute trailing indicators and causal one-bar crossings."""
        data = ema(
            data.copy(), source_column="Close", period=self.fast_ema_period,
            result_column="ema_fast",
        )
        data = ema(
            data, source_column="Close", period=self.slow_ema_period,
            result_column="ema_slow",
        )
        data = rsi(data, source_column="Close", period=self.rsi_period)
        data = macd(data, source_column="Close")
        data = bollinger_bands(data, source_column="Close", period=20)
        data = atr(data, source_column="Close", period=14, result_column="atr")
        data["ema_spread"] = data["ema_fast"] - data["ema_slow"]
        data["atr_percent"] = 100 * data["atr"] / data["Close"]
        for output, column, threshold in (
            ("trend_turn", "ema_spread", 0),
            ("macd_turn", "macd_histogram", 0),
            ("rsi_recovery", "rsi", self.rsi_recovery_level),
        ):
            data[output] = (
                (data[column] > threshold)
                & (data[column].shift(1) <= threshold)
            ).astype(float)
        distance = data["Close"] - data["bollinger_lower"]
        data["band_reentry"] = (
            (distance > 0) & (distance.shift(1) <= 0)
        ).astype(float)
        return data
