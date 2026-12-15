"""Confluence-based trend-following showcase strategies."""

from .ema_crossover_strategy import TrendFollowingStrategy
from .rsi_ema_strategy import RSIEMAStrategy
from .trend_pullback import TrendPullbackStrategy

__all__ = [
    "TrendFollowingStrategy",
    "RSIEMAStrategy",
    "TrendPullbackStrategy",
]
