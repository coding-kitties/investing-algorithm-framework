from .markdown import create_markdown_table, \
    create_backtest_metrics_table, create_trade_metrics_table, show_study, \
    show_trade_insights, show_backtest_summaries, show_backtest_runs, \
    DEFAULT_TRADE_METRIC_COLUMNS, create_cross_study_metrics_table
from .backtest_data_ranges import generate_rolling_backtest_windows, \
    generate_anchored_backtest_windows, \
    generate_k_fold_backtest_windows
from .backtest_window_analysis import analyze_backtest_windows, \
    plot_backtest_windows, plot_window_correlation_matrix
from .ranking import create_weights, rank_results
from .bundle_inspection import print_bundle_summary
from .top_selection import load_top_selection, TopSelection
from .robustness import rank_by_cross_study_robustness
from .charts import (
    equity_chart, equity_drawdown_chart, equity_drawdowns, drawdown_chart,
    returns_chart, calendar_returns_chart, return_distribution_chart,
    monthly_return_heatmap, monthly_returns_heatmap,
    yearly_return_heatmap, yearly_returns_heatmap,
    rolling_risk_chart, price_chart, portfolio_chart, correlation_chart,
    window_chart, window_comparison_chart, window_correlation_chart,
    monte_carlo_chart, create_equity_drawdown_chart,
    create_equity_chart, create_layered_equity_chart, create_drawdown_chart,
    create_returns_chart, create_calendar_returns_chart,
    create_total_returns_chart, create_monthly_returns_chart,
    create_yearly_returns_chart,
    create_return_distribution_chart, create_rolling_risk_chart,
    create_rolling_sharpe_chart, create_backtest_window_chart,
    create_rolling_sortino_chart, create_rolling_volatility_chart,
    create_price_chart, create_portfolio_chart, create_correlation_chart,
    create_window_chart, create_window_comparison_chart,
    create_monte_carlo_chart,
    create_window_correlation_chart,
)
from .tables import (
    backtest_table,
    create_metrics_table, create_trades_table, create_orders_table,
    create_protective_rules_table, create_study_results_table,
    create_window_coverage_table,
)
# Import from new location for backward compatibility
from investing_algorithm_framework.services.data_providers.data import \
    fill_missing_timeseries_data, get_missing_timeseries_data_entries

__all__ = [
    "create_markdown_table",
    "create_backtest_metrics_table",
    "create_trade_metrics_table",
    "create_cross_study_metrics_table",
    "show_study",
    "show_trade_insights",
    "show_backtest_summaries",
    "show_backtest_runs",
    "DEFAULT_TRADE_METRIC_COLUMNS",
    "generate_rolling_backtest_windows",
    "generate_anchored_backtest_windows",
    "generate_k_fold_backtest_windows",
    "analyze_backtest_windows",
    "plot_backtest_windows",
    "plot_window_correlation_matrix",
    "create_weights",
    "rank_results",
    "fill_missing_timeseries_data",
    "get_missing_timeseries_data_entries",
    "print_bundle_summary",
    "load_top_selection",
    "TopSelection",
    "rank_by_cross_study_robustness",
    "equity_chart",
    "equity_drawdown_chart",
    "equity_drawdowns",
    "drawdown_chart",
    "returns_chart",
    "monthly_return_heatmap",
    "monthly_returns_heatmap",
    "yearly_return_heatmap",
    "yearly_returns_heatmap",
    "calendar_returns_chart",
    "return_distribution_chart",
    "rolling_risk_chart",
    "price_chart",
    "portfolio_chart",
    "correlation_chart",
    "window_chart",
    "window_comparison_chart",
    "window_correlation_chart",
    "monte_carlo_chart",
    "backtest_table",
    "create_equity_drawdown_chart",
    "create_layered_equity_chart",
    "create_equity_chart",
    "create_drawdown_chart",
    "create_returns_chart",
    "create_total_returns_chart",
    "create_monthly_returns_chart",
    "create_yearly_returns_chart",
    "create_calendar_returns_chart",
    "create_return_distribution_chart",
    "create_rolling_risk_chart",
    "create_rolling_sharpe_chart",
    "create_rolling_sortino_chart",
    "create_rolling_volatility_chart",
    "create_backtest_window_chart",
    "create_price_chart",
    "create_portfolio_chart",
    "create_correlation_chart",
    "create_window_chart",
    "create_window_comparison_chart",
    "create_monte_carlo_chart",
    "create_metrics_table",
    "create_trades_table",
    "create_orders_table",
    "create_protective_rules_table",
    "create_study_results_table",
    "create_window_coverage_table",
    "create_window_correlation_chart",
]
