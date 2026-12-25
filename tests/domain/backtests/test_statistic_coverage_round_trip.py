"""Issue #642: ``statistic_coverage`` survives every summary wire shape.

Covers the summary dict and JSON file, the bundle, the flat index row,
a real ``index.parquet`` and the SQLite index (including a database
created before the column existed), plus files saved before the field
existed.
"""
import os
import shutil
import sqlite3
import tempfile
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from investing_algorithm_framework.domain import (
    Backtest,
    BacktestIndexRow,
    BacktestSummaryMetrics,
    BUNDLE_EXT,
)
from investing_algorithm_framework.domain.backtesting.backtest_utils import (
    _write_index,
)
from investing_algorithm_framework.domain.backtesting.bundle import (
    save_bundle,
)
from investing_algorithm_framework.services.backtest_index import (
    SqliteBacktestIndex,
)


_FIXTURE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "resources",
    "backtest_reports_for_testing",
    "test_algorithm_backtest",
)

COVERAGE = {
    "sharpe_ratio": {
        "valid_window_count": 1,
        "missing_window_ids": [1],
        "reason": "nonfinite_value",
    },
    "consistency_score": {
        "missing_window_ids": [1],
        "reason": "nonfinite_value",
    },
}

# None: summary saved before the field existed or not computed.
# {}: computed, nothing left out.
COVERAGE_VALUES = (None, {}, COVERAGE)


def _summary(coverage):
    return BacktestSummaryMetrics(
        window_count_evaluated=2,
        sharpe_ratio=1.5,
        statistic_coverage=coverage,
    )


class TestStatisticCoverageRoundTrip(TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    def test_summary_dict_json_and_flat_row(self):
        for coverage in COVERAGE_VALUES:
            with self.subTest(coverage=coverage):
                summary = _summary(coverage)

                from_dict = BacktestSummaryMetrics.from_dict(
                    summary.to_dict()
                )
                summary.save(self._path("summary.json"))
                from_file = BacktestSummaryMetrics.open(
                    self._path("summary.json")
                )
                flat = BacktestIndexRow(
                    algorithm_id="a1", summary_metrics=summary
                ).to_flat_dict()
                from_flat = BacktestIndexRow.from_flat_dict(flat)

                self.assertEqual(from_dict.statistic_coverage, coverage)
                self.assertEqual(from_file.statistic_coverage, coverage)
                self.assertEqual(
                    from_flat.summary_metrics.statistic_coverage, coverage
                )

    def test_bundle(self):
        for coverage in COVERAGE_VALUES:
            backtest = Backtest.open(_FIXTURE)
            backtest.vector_summary.statistic_coverage = coverage
            path = self._path("report" + BUNDLE_EXT)
            save_bundle(backtest, path)
            for summary_only in (False, True):
                with self.subTest(
                    coverage=coverage, summary_only=summary_only
                ):
                    loaded = Backtest.open(path, summary_only=summary_only)
                    self.assertEqual(
                        loaded.vector_summary.statistic_coverage, coverage
                    )

    def test_parquet_index(self):
        backtests = []
        for algorithm_id, coverage in (("with", COVERAGE), ("legacy", None)):
            backtest = Backtest.open(_FIXTURE)
            backtest.algorithm_id = algorithm_id
            backtest.vector_summary.statistic_coverage = coverage
            backtests.append(backtest)
        _write_index(self.tmp, backtests)

        frame = pd.read_parquet(self._path("index.parquet"))
        rows = {
            row.algorithm_id: row for row in (
                BacktestIndexRow.from_flat_dict(record)
                for record in frame.to_dict("records")
            )
        }

        self.assertEqual(
            rows["with"].summary_metrics.statistic_coverage, COVERAGE
        )
        self.assertIsNone(rows["legacy"].summary_metrics.statistic_coverage)

    def test_sqlite_index_created_before_the_column(self):
        index_path = self._path("index.sqlite")
        legacy_row = BacktestIndexRow(
            algorithm_id="legacy", bundle_path="legacy.iafbt",
            engine_type="vector", summary_metrics=_summary(None),
        )
        with SqliteBacktestIndex.create(index_path) as idx:
            idx.upsert(legacy_row)
        # Make the file look like one written before this change.
        conn = sqlite3.connect(index_path)
        conn.execute(
            'ALTER TABLE "backtest_index" '
            'DROP COLUMN "summary_statistic_coverage"'
        )
        conn.commit()
        conn.close()

        with SqliteBacktestIndex.open(index_path) as idx:
            for i, coverage in enumerate(COVERAGE_VALUES[1:]):
                idx.upsert(BacktestIndexRow(
                    algorithm_id=f"new{i}", bundle_path=f"new{i}.iafbt",
                    engine_type="vector", summary_metrics=_summary(coverage),
                ))
            rows = {row.algorithm_id: row for row in idx.iter_rows()}

        self.assertIsNone(rows["legacy"].summary_metrics.statistic_coverage)
        self.assertEqual(rows["legacy"].summary_metrics.sharpe_ratio, 1.5)
        self.assertEqual(rows["new0"].summary_metrics.statistic_coverage, {})
        self.assertEqual(
            rows["new1"].summary_metrics.statistic_coverage, COVERAGE
        )

    def test_files_saved_before_the_field_still_load(self):
        # Simulate the old writer: summary dicts without the key.
        original_to_dict = BacktestSummaryMetrics.to_dict

        def legacy_to_dict(summary):
            data = original_to_dict(summary)
            data.pop("statistic_coverage", None)
            return data

        backtest = Backtest.open(_FIXTURE)
        with patch.object(BacktestSummaryMetrics, "to_dict", legacy_to_dict):
            _summary(COVERAGE).save(self._path("legacy.json"))
            save_bundle(backtest, self._path("legacy" + BUNDLE_EXT))

        summary = BacktestSummaryMetrics.open(self._path("legacy.json"))
        loaded = Backtest.open(self._path("legacy" + BUNDLE_EXT))

        self.assertIsNone(summary.statistic_coverage)
        self.assertEqual(summary.sharpe_ratio, 1.5)
        self.assertIsNone(loaded.vector_summary.statistic_coverage)

    def test_empty_tabular_cell_loads_as_none(self):
        # pandas fills a missing object cell with NaN.
        restored = BacktestIndexRow.from_flat_dict({
            "algorithm_id": "a1",
            "summary.sharpe_ratio": 1.5,
            "summary.statistic_coverage": float("nan"),
        })
        self.assertIsNone(restored.summary_metrics.statistic_coverage)
