"""RSI/EMA rebound entries expressed as confluence cards."""

import pandas as pd
from pyindicators import ema, rsi

from investing_algorithm_framework import (
    ConfluenceScoreConfig, ConfluenceScoringStrategy, DataSource,
    IndicatorConfig, IndicatorRule, PositionSize, Schedule, SignalSide,
    StopLossRule, TakeProfitRule, TimeUnit,
)


class RSIEMAStrategy(ConfluenceScoringStrategy):
    """Comparison baseline: buy rare oversold rebounds above EMA.

    Entry requires RSI < 30 AND Close > EMA. Exit requires RSI >= 70 OR
    Close < EMA. A fixed stop loss and take profit cover the entire trade;
    new positions request 25% of portfolio value. Percentage arguments use
    percentage points (for example, 5 means 5%, not 0.05).
    """
    schedule = Schedule.every(2, TimeUnit.HOUR)
    symbols = ["BTC"]

    def __init__(
        self,
        ema_period: int,
        rsi_period: int,
        take_profit_percentage: float,
        stop_loss_percentage: float,
    ):
        self.ema_period = ema_period
        self.rsi_period = rsi_period
        self.take_profit_percentage = take_profit_percentage
        self.stop_loss_percentage = stop_loss_percentage
        warmup = max(ema_period, rsi_period) + 1
        super().__init__(
            algorithm_id=(
                f"EMA{ema_period}-RSI{rsi_period}"
                f"-TP{take_profit_percentage}-SL{stop_loss_percentage}"
            ),
            data_sources=[
                DataSource(
                    identifier="btc_2h",
                    symbol="BTC/EUR",
                    market="BITVAVO",
                    data_type="OHLCV",
                    time_frame="2h",
                    warmup_window=warmup,
                    pandas=True,
                ),
            ],
            indicator_configs=self._create_indicator_configs(),
            confluence_cards=self._create_confluence_cards(),
            position_sizes=[
                PositionSize(symbol="BTC", percentage_of_portfolio=25),
            ],
            stop_losses=[
                StopLossRule(
                    symbol="BTC", percentage_threshold=stop_loss_percentage,
                    sell_percentage=100, trailing=False,
                ),
            ],
            take_profits=[
                TakeProfitRule(
                    symbol="BTC", percentage_threshold=take_profit_percentage,
                    sell_percentage=100, trailing=False,
                ),
            ],
        )
        self.set_parameters({
            "ema_period": ema_period,
            "rsi_period": rsi_period,
            "take_profit_percentage": take_profit_percentage,
            "stop_loss_percentage": stop_loss_percentage,
        })

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """Add causal RSI/EMA columns without changing shared candles."""
        data = ema(
            data.copy(), source_column="Close", period=self.ema_period,
            result_column="ema",
        )
        data = rsi(
            data, source_column="Close", period=self.rsi_period,
            result_column="rsi",
        )
        data["ema_distance"] = data["Close"] - data["ema"]
        return data

    def _create_indicator_configs(self) -> list[IndicatorConfig]:
        """Calculate both outputs together using PyIndicators."""
        return [
            IndicatorConfig(
                id="momentum", calculate=self.calculate_indicators,
                data_source="btc_2h", timeframe="2h",
                output_columns=["rsi", "ema_distance"],
                minimum_history=max(self.ema_period, self.rsi_period) + 1,
                execution="precompute",
            ),
        ]

    def _create_confluence_cards(self) -> list[ConfluenceScoreConfig]:
        """Two unit-weight entry confirmations implement AND; exits use OR."""
        return [
            ConfluenceScoreConfig(
                id="long_entry", side=SignalSide.OPEN_LONG, symbols=["BTC"],
                rules={
                    "oversold": IndicatorRule(
                        indicator_id="momentum", output_column="rsi",
                        threshold=30, comparison="lt",
                        group_weights={"primary": 1},
                    ),
                    "above_ema": IndicatorRule(
                        indicator_id="momentum", output_column="ema_distance",
                        threshold=0, comparison="gt",
                        group_weights={"primary": 1},
                    ),
                },
                group_thresholds={"primary": 2},
            ),
            ConfluenceScoreConfig(
                id="long_exit", side=SignalSide.CLOSE_LONG, symbols=["BTC"],
                rules={
                    "overbought": IndicatorRule(
                        indicator_id="momentum", output_column="rsi",
                        threshold=70, comparison="ge",
                        group_weights={"primary": 1},
                    ),
                    "below_ema": IndicatorRule(
                        indicator_id="momentum", output_column="ema_distance",
                        threshold=0, comparison="lt",
                        group_weights={"primary": 1},
                    ),
                },
                group_thresholds={"primary": 1},
            ),
        ]
