from quantrig.app.app import App, AppHook
from quantrig.app.stateless import StatelessAction
from quantrig.app.strategy import TradingStrategy
from .confluence_scoring_strategy import ConfluenceScoringStrategy
from quantrig.app.task import Task
from quantrig.app.web import create_fastapi_app
from .algorithm import Algorithm
from .context import Context
from .reporting import add_html_report, \
    BacktestReport, pretty_print_backtest, pretty_print_trades, \
    pretty_print_positions, pretty_print_orders, \
    get_equity_curve_with_drawdown_chart, \
    get_rolling_sharpe_ratio_chart, \
    get_monthly_returns_heatmap_chart, \
    get_yearly_returns_bar_chart, get_equity_curve_chart, \
    get_ohlcv_data_completeness_chart, get_entry_and_exit_signals


__all__ = [
    "Algorithm",
    "App",
    "create_fastapi_app",
    "TradingStrategy",
    "ConfluenceScoringStrategy",
    "StatelessAction",
    "Task",
    "AppHook",
    "Context",
    "add_html_report",
    "BacktestReport",
    "pretty_print_backtest",
    "pretty_print_trades",
    "pretty_print_positions",
    "pretty_print_orders",
    "get_equity_curve_with_drawdown_chart",
    "get_rolling_sharpe_ratio_chart",
    "get_monthly_returns_heatmap_chart",
    "get_yearly_returns_bar_chart",
    "get_ohlcv_data_completeness_chart",
    "get_entry_and_exit_signals",
    "get_equity_curve_chart",
]
