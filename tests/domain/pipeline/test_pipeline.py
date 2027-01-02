"""Unit tests for the Pipeline base class introspection.

See ``investing_algorithm_framework/domain/pipeline/pipeline.py`` and
``docs/architecture/strategy/pipeline-api.md`` (Phase 1, #501).
"""
from __future__ import annotations

import unittest
from datetime import datetime

import polars as pl

from investing_algorithm_framework import (
    AverageDollarVolume,
    CrossSectionalMean,
    Pipeline,
    Returns,
    RollingBeta,
    SMA,
    Volatility,
)


class _Screener(Pipeline):
    dollar_volume = AverageDollarVolume(window=5)
    momentum = Returns(window=3)
    universe = dollar_volume.top(2)
    alpha = momentum.rank(mask=universe)


class TestPipelineIntrospection(unittest.TestCase):

    def test_pipeline_collects_columns_excluding_universe(self):
        cols = _Screener.get_columns()
        self.assertEqual(
            list(cols.keys()), ["dollar_volume", "momentum", "alpha"]
        )
        self.assertIs(_Screener.get_universe(), _Screener.universe)

    def test_pipeline_required_columns_union(self):
        required = _Screener.required_columns()
        # AverageDollarVolume needs close+volume, Returns needs close
        self.assertIn("close", required)
        self.assertIn("volume", required)

    def test_pipeline_required_window_is_max(self):
        self.assertEqual(_Screener.required_window(), 5)

    def test_volatility_requires_two_returns_for_sample_deviation(self):
        with self.assertRaisesRegex(ValueError, "Volatility window"):
            Volatility(window=1)

    def test_required_window_is_the_first_length_with_a_value(self):
        returns = Returns(window=1)
        factors = {
            "sma": SMA(window=4),
            "returns": Returns(window=4),
            "volatility": Volatility(window=4),
            "beta": RollingBeta(returns, CrossSectionalMean(returns), 4),
            "nested_beta": RollingBeta(
                Returns(window=3), Returns(window=2), window=4),
            "ranked": Returns(window=4).rank(),
            "ratio": Returns(window=2) / Volatility(window=4),
        }
        closes = {
            "AAA": [10, 12, 11, 14, 13, 17, 15, 19],
            "BBB": [20, 19, 23, 22, 21, 25, 28, 24],
        }

        for name, factor in factors.items():
            with self.subTest(factor=name):
                lengths = [
                    bars for bars in range(1, 9)
                    if factor.compute_panel(pl.DataFrame([
                        {
                            "datetime": datetime(2024, 1, 1 + i),
                            "symbol": symbol,
                            "close": float(close),
                        }
                        for symbol, values in closes.items()
                        for i, close in enumerate(values[:bars])
                    ])).is_not_null().any()
                ]
                self.assertEqual(factor.required_window(), lengths[0])

    def test_pipeline_name_defaults_to_class_name(self):
        self.assertEqual(_Screener.name(), "_Screener")

    def test_pipeline_with_no_columns_raises(self):
        with self.assertRaisesRegex(TypeError, "declares no factor columns"):
            class _Empty(Pipeline):
                pass

    def test_pipeline_universe_must_be_filter(self):
        with self.assertRaisesRegex(TypeError, "must be a Filter"):
            class _BadUniverse(Pipeline):
                momentum = Returns(window=3)
                # Returns is a Factor, not a Filter
                universe = momentum

    def test_pipeline_inheritance_collects_parent_columns(self):
        class _Child(_Screener):
            sma = SMA(window=4)

        cols = _Child.get_columns()
        # Child columns + parent columns
        self.assertIn("sma", cols)
        self.assertIn("dollar_volume", cols)
        self.assertIn("momentum", cols)
        self.assertIn("alpha", cols)


if __name__ == "__main__":
    unittest.main()
