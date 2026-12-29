"""Compatibility exports for QuantRig VIZ."""

from quantrig_viz.reporting.backtest_report import (  # noqa: F401
    logger, STRATEGY_COLORS, BENCHMARK_COLORS, DCA_COLORS, RISK_FREE_COLOR,
    EQUAL_WEIGHT_COLOR, DEFAULT_RISK_FREE_RATE, _TEMPLATE_DIR, _read_template,
    _read_logo_base64, _filter_pct, _filter_ratio, _filter_abs_pct, _fmt_date,
    _fmt_datetime, _is_na, _downsample, BacktestReport,
)
