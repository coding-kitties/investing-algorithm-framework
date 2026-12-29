"""Trend-following strategy: EMA(fast) crossing EMA(slow)."""
from __future__ import annotations

import pandas as pd
from pyindicators import crossover, crossunder, ema

from investing_algorithm_framework import (
    ConfluenceScoreConfig,
    ConfluenceScoringStrategy,
    DataSource,
    DataType,
    IndicatorConfig,
    IndicatorRule,
    PositionSize,
    Schedule,
    SignalSide,
    TimeFrame,
    TimeUnit,
)


class TrendFollowingStrategy(ConfluenceScoringStrategy):
    algorithm_id = "trend-following-ema-crossover"
    market = "BITVAVO"

    def __init__(
        self,
        symbol: str = "BTC/EUR",
        time_frame: str = "2h",
        fast_period: int = 20,
        slow_period: int = 50,
    ):
        self.symbol = symbol
        self.time_frame = time_frame
        self.fast_period = fast_period
        self.slow_period = slow_period

        symbols = [symbol.split("/")[0]]
        data_sources = [
            DataSource(
                identifier=f"{symbol}-ohlcv",
                data_type=DataType.OHLCV,
                market=self.market,
                symbol=symbol,
                time_frame=time_frame,
                warmup_window=slow_period + 10,
                pandas=True,
            )
        ]
        super().__init__(
            algorithm_id=self.algorithm_id,
            schedule=Schedule.every(
                TimeFrame.from_value(time_frame).amount_of_minutes,
                TimeUnit.MINUTE,
            ),
            symbols=symbols,
            data_sources=data_sources,
            position_sizes=[
                PositionSize(
                    symbol=symbols[0], percentage_of_portfolio=20,
                ),
            ],
            indicator_configs=[
                IndicatorConfig(
                    id="ema_cross", calculate=self._prepare,
                    data_source=f"{symbol}-ohlcv", timeframe=time_frame,
                    output_columns=["x_up", "x_dn"],
                    minimum_history=max(fast_period, slow_period) + 1,
                    execution="precompute",
                ),
            ],
            confluence_cards=[
                ConfluenceScoreConfig(
                    id=name, side=side, symbols=symbols,
                    rules={
                        "cross": IndicatorRule(
                            indicator_id="ema_cross", output_column=column,
                            threshold=0, comparison="gt",
                            group_weights={"primary": 1},
                        ),
                    },
                    group_thresholds={"primary": 1},
                )
                for name, side, column in (
                    ("long_entry", SignalSide.OPEN_LONG, "x_up"),
                    ("long_exit", SignalSide.CLOSE_LONG, "x_dn"),
                )
            ],
        )
        self.set_parameters({
            "symbol": symbol,
            "time_frame": time_frame,
            "fast_period": fast_period,
            "slow_period": slow_period,
        })

    def _prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        df = ema(df.copy(), period=self.fast_period,
                 source_column="Close", result_column="ema_fast")
        df = ema(df, period=self.slow_period,
                 source_column="Close", result_column="ema_slow")
        df = crossover(df, first_column="ema_fast",
                       second_column="ema_slow", result_column="x_up")
        df = crossunder(df, first_column="ema_fast",
                        second_column="ema_slow", result_column="x_dn")
        df["x_up"] = df["x_up"].fillna(False).astype(float)
        df["x_dn"] = df["x_dn"].fillna(False).astype(float)
        return df
