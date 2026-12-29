"""Compatibility exports for QuantRig VIZ."""

from quantrig_viz.tables.table import (  # noqa: F401
    _IDENTITY, _SUMMARY_DIAGNOSTIC_COLUMNS, _COMPACT_SUMMARY_METRICS,
    AnalysisTable, _table, _summary_records, _coverage, _metric_cell,
    create_metrics_table, create_window_coverage_table,
    create_study_results_table, create_trades_table, create_orders_table,
    create_protective_rules_table, backtest_table,
)
