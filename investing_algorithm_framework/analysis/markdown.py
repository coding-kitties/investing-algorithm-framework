"""Compatibility exports for QuantRig VIZ."""

from quantrig_viz.markdown import (  # noqa: F401
    create_markdown_table, DEFAULT_METRIC_COLUMNS, _PERCENT_RATIO_ATTRS,
    DEFAULT_SUMMARY_METRIC_COLUMNS, DEFAULT_LEGACY_SUMMARY_METRIC_COLUMNS,
    DEFAULT_TRADE_METRIC_COLUMNS, create_backtest_metrics_table,
    create_trade_metrics_table, create_cross_study_metrics_table,
    _get_summary, _get_runs, _format_window_dates, _normalise_window_filter,
    _run_matches_any, _run_matches, show_study, show_trade_insights,
    _study_label, _selection_label, show_backtest_summaries,
    show_backtest_runs, _count_matching_runs,
)
