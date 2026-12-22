"""The declared ``max_drawdown`` sign convention must survive persistence.

``Backtest.open`` and ``Backtest.save`` rebuild summaries from the per-run
metrics, so the declaration lives on each run. These tests cover the
directory, bundle and index formats. See issue #643.
"""
import os
import tempfile
from datetime import datetime, timezone
from unittest import TestCase

from investing_algorithm_framework.domain import (
    Backtest,
    BacktestDateRange,
    BacktestMetrics,
    BacktestRun,
    BacktestWindow,
)
from investing_algorithm_framework.domain.backtesting.backtest_index_row \
    import BacktestIndexRow
from investing_algorithm_framework.services.backtest_index import (
    SqliteBacktestIndex,
)


def _make_run(month, max_drawdown):
    window = BacktestWindow(
        train_range=BacktestDateRange(
            start_date=datetime(2023, month, 1, tzinfo=timezone.utc),
            end_date=datetime(2023, month, 28, tzinfo=timezone.utc),
        )
    )
    return BacktestRun(
        backtest_window=window,
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        number_of_runs=1,
        initial_unallocated=1000,
        backtest_metrics=BacktestMetrics(
            backtest_window=window, max_drawdown=max_drawdown,
        ),
    )


def _make_backtest(convention=None):
    backtest = Backtest(
        algorithm_id="legacy",
        vector_runs=[_make_run(1, -0.10), _make_run(3, -0.40)],
    )
    for run in backtest.get_all_backtest_runs():
        run.backtest_metrics.max_drawdown_sign_convention = convention
    backtest.regenerate_summaries()
    return backtest


class TestDrawdownSignConvention(TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def _assert_migrated(self, summary):
        self.assertEqual(summary.max_drawdown, 0.40)
        self.assertEqual(summary.max_drawdown_migration, "signed_legacy")
        self.assertIsNone(summary.max_drawdown_unavailable_reason)

    def _assert_unavailable(self, summary):
        self.assertIsNone(summary.max_drawdown)
        self.assertIsNone(summary.max_drawdown_migration)
        self.assertIn("2023-03-01", summary.max_drawdown_unavailable_reason)

    def test_declaring_the_convention_migrates_on_recompute(self):
        backtest = _make_backtest()
        self._assert_unavailable(backtest.vector_summary)

        for run in backtest.get_all_backtest_runs():
            run.backtest_metrics.max_drawdown_sign_convention = \
                "signed_legacy"
        backtest.regenerate_summaries()

        self._assert_migrated(backtest.vector_summary)
        self.assertEqual(
            [run.backtest_metrics.max_drawdown
             for run in backtest.get_all_backtest_runs()],
            [-0.10, -0.40],
        )

    def test_directory_round_trip(self):
        for convention, check in (
            ("signed_legacy", self._assert_migrated),
            (None, self._assert_unavailable),
        ):
            with self.subTest(convention=convention):
                path = os.path.join(self.tmp, f"directory-{convention}")
                _make_backtest(convention).save(path)
                check(Backtest.open(path).vector_summary)

    def test_bundle_round_trip(self):
        for convention, check in (
            ("signed_legacy", self._assert_migrated),
            (None, self._assert_unavailable),
        ):
            with self.subTest(convention=convention):
                path = os.path.join(self.tmp, f"{convention}.obtf")
                _make_backtest(convention).save_bundle(path)
                restored = Backtest.open_bundle(path)
                check(restored.vector_summary)
                restored.regenerate_summaries()
                check(restored.vector_summary)

    def test_index_round_trip(self):
        for convention, check in (
            ("signed_legacy", self._assert_migrated),
            (None, self._assert_unavailable),
        ):
            with self.subTest(convention=convention):
                row = _make_backtest(convention).index_rows(
                    bundle_path="legacy.obtf"
                )[0]
                check(BacktestIndexRow.from_flat_dict(
                    row.to_flat_dict()
                ).summary_metrics)

                index = SqliteBacktestIndex.create(
                    os.path.join(self.tmp, f"{convention}.sqlite")
                )
                self.addCleanup(index.close)
                index.upsert(row)
                check(next(iter(index.iter_rows())).summary_metrics)
