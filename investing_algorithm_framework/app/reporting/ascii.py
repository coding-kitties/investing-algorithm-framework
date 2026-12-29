"""Compatibility exports for QuantRig VIZ."""

from quantrig_viz.reporting.ascii import (  # noqa: F401
    COLOR_RED, COLOR_PURPLE, COLOR_RESET, COLOR_GREEN, COLOR_YELLOW,
    BACKTEST_REPORT_FILE_NAME_PATTERN, format_date, is_positive,
    pretty_print_profit_evaluation, pretty_print_growth_evaluation,
    pretty_print_stop_losses, pretty_print_take_profits,
    pretty_print_date_ranges, pretty_print_price_efficiency,
    pretty_print_orders, pretty_print_positions, pretty_print_trades,
    print_number_of_runs, pretty_print_backtest,
    get_start_date_from_backtest_report_file,
    get_end_date_from_backtest_report_file,
    get_algorithm_name_from_backtest_report_file,
)
