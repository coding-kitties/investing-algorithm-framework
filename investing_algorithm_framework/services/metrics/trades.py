from statistics import median
from typing import List, Tuple

from investing_algorithm_framework.domain import Trade, TradeStatus, \
    BacktestRun


def summarize_trade_history(trades, requested):
    """Compute compatible scalar metrics in one bounded history scan."""
    counts = {'total': 0, 'closed': 0, 'open': 0, 'positive': 0,
              'negative': 0, 'winning': 0, 'current_winning': 0}
    directions = {
        side: {'total': 0, 'closed': 0, 'positive': 0, 'negative': 0}
        for side in ('long', 'short')
    }
    gross_profit = gross_loss = total_size = total_duration = 0.0
    for trade in trades:
        counts['total'] += 1
        side = directions['short' if trade.is_short else 'long']
        side['total'] += 1
        gain = trade.net_gain_absolute
        if gain > 0:
            counts['current_winning'] += 1
        if 'average_trade_size' in requested:
            total_size += trade.amount * trade.open_price
        if TradeStatus.OPEN.equals(trade.status):
            counts['open'] += 1
        if not TradeStatus.CLOSED.equals(trade.status):
            continue
        realized_gain = trade.net_gain
        if realized_gain > 0:
            gross_profit += realized_gain
        elif realized_gain < 0:
            gross_loss -= realized_gain
        counts['closed'] += 1
        side['closed'] += 1
        counts['winning'] += int(trade.net_gain > 0)
        if gain > 0:
            counts['positive'] += 1
            side['positive'] += 1
        elif gain < 0:
            counts['negative'] += 1
            side['negative'] += 1
        if 'average_trade_duration' in requested:
            total_duration += (
                trade.closed_at - trade.opened_at).total_seconds() / 3600
    total = counts['total']
    closed = counts['closed']
    result = {
        'number_of_trades': total,
        'number_of_trades_closed': closed,
        'number_of_trades_opened': counts['open'],
        'number_of_trades_open_at_end': counts['open'],
        'number_of_positive_trades': counts['positive'],
        'number_of_negative_trades': counts['negative'],
        'percentage_positive_trades': (
            counts['positive'] / closed * 100.0 if closed else 0.0),
        'percentage_negative_trades': (
            counts['negative'] / closed * 100.0 if closed else 0.0),
        'win_rate': counts['winning'] / closed if closed else 0.0,
        'current_win_rate': (
            counts['current_winning'] / total if total else 0.0),
        'gross_profit': gross_profit,
        'gross_loss': gross_loss,
        'profit_factor': (gross_profit / gross_loss if gross_loss else
                          float('inf') if gross_profit > 0 else 0.0),
        'average_trade_size': total_size / total if total else 0.0,
        'average_trade_duration': total_duration / closed if closed else 0.0,
    }
    for side, values in directions.items():
        result[f'number_of_{side}_trades'] = values['total']
        result[f'number_of_{side}_trades_closed'] = values['closed']
        result[f'number_of_winning_{side}_trades'] = values['positive']
        result[f'number_of_losing_{side}_trades'] = values['negative']
        result[f'{side}_win_rate'] = (
            values['positive'] / values['closed'] if values['closed'] else 0.0)
    return result


def get_directional_trade_statistics(trades: List[Trade]) -> dict:
    """Return long/short trade counts and closed-trade win rates."""
    statistics = {}
    for side, is_short in (("long", False), ("short", True)):
        side_trades = [
            trade for trade in (trades or [])
            if bool(getattr(trade, "is_short", False)) is is_short
        ]
        closed_trades = [
            trade for trade in side_trades
            if TradeStatus.CLOSED.equals(trade.status)
        ]
        winning_trades = [
            trade for trade in closed_trades
            if trade.net_gain_absolute > 0
        ]
        losing_trades = [
            trade for trade in closed_trades
            if trade.net_gain_absolute < 0
        ]
        statistics[f"number_of_{side}_trades"] = len(side_trades)
        statistics[f"number_of_{side}_trades_closed"] = len(closed_trades)
        statistics[f"number_of_winning_{side}_trades"] = len(winning_trades)
        statistics[f"number_of_losing_{side}_trades"] = len(losing_trades)
        statistics[f"{side}_win_rate"] = (
            len(winning_trades) / len(closed_trades)
            if closed_trades else 0.0
        )
    return statistics


def get_positive_trades(
    trades: List[Trade]
) -> Tuple[int, float]:
    """
    Calculate the number and percentage of positive trades.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        Tuple[int, float]: A tuple containing the number of positive trades
            and the percentage of positive trades.
    """
    if trades is None or len(trades) == 0:
        return 0, 0.0

    closed_trades = [
        trade for trade in trades if TradeStatus.CLOSED.equals(trade.status)
    ]

    positive_trades = [
        trade for trade in closed_trades if trade.net_gain_absolute > 0
    ]
    number_of_positive_trades = len(positive_trades)
    percentage_positive_trades = (
        (number_of_positive_trades / len(closed_trades)) * 100.0
        if len(closed_trades) > 0 else 0.0
    )
    return number_of_positive_trades, percentage_positive_trades


def get_negative_trades(
    trades: List[Trade]
) -> Tuple[int, float]:
    """
    Calculate the number and percentage of negative trades.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        Tuple[int, float]: A tuple containing the number of negative trades
            and the percentage ofr negative trades.
    """
    if trades is None or len(trades) == 0:
        return 0, 0.0

    closed_trades = [
        trade for trade in trades if TradeStatus.CLOSED.equals(trade.status)
    ]

    negative_trades = [
        trade for trade in closed_trades if trade.net_gain_absolute < 0
    ]
    number_of_negative_trades = len(negative_trades)
    percentage_negative_trades = (
        (number_of_negative_trades / len(closed_trades)) * 100.0
        if len(closed_trades) > 0 else 0.0
    )
    return number_of_negative_trades, percentage_negative_trades


def get_number_of_trades(
    trades: List[Trade]
) -> int:
    """
    Calculate the total number of trades.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        int: The total number of trades.
    """
    if trades is None:
        return 0

    return len(trades)


def get_number_of_open_trades(
    trades: List[Trade]
) -> int:
    """
    Calculate the number of open trades.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        int: The number of open trades.
    """
    if trades is None:
        return 0

    open_trades = [
        trade for trade in trades if TradeStatus.OPEN.equals(trade.status)
    ]
    return len(open_trades)


def get_number_of_closed_trades(
    trades: List[Trade]
) -> int:
    """
    Calculate the number of closed trades.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        int: The number of closed trades.
    """
    if trades is None:
        return 0

    closed_trades = [
        trade for trade in trades if TradeStatus.CLOSED.equals(trade.status)
    ]
    return len(closed_trades)


def get_average_trade_duration(
    trades: List[Trade]
) -> float:
    """
    Calculate the average duration of closed trades in hours.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        float: The average trade duration in hours.
    """
    if trades is None:
        return 0.0

    total_duration = 0.0

    for trade in trades:
        if TradeStatus.CLOSED.equals(trade.status):
            total_duration += (trade.closed_at - trade.opened_at)\
                                  .total_seconds() / 3600

    number_of_trades = get_number_of_closed_trades(trades)
    return total_duration / number_of_trades if number_of_trades > 0 else 0.0


def get_current_average_trade_duration(
    trades: List[Trade], backtest_run: BacktestRun
) -> float:
    """
    Calculate the average duration of currently closed and open trades
    in hours.

    Args:
        trades (List[Trade]): List of Trade objects.
        backtest_run (BacktestRun): The backtest run containing trades.

    Returns:
        float: The average trade duration in hours.
    """
    if trades is None:
        return 0.0

    total_duration = 0.0

    for trade in trades:

        if TradeStatus.CLOSED.equals(trade.status):
            total_duration += (trade.closed_at - trade.opened_at)\
                                  .total_seconds() / 3600
        else:
            total_duration += (
                  backtest_run.backtest_end_date - trade.opened_at
            ).total_seconds() / 3600

    number_of_trades = len(trades)
    return total_duration / number_of_trades if number_of_trades > 0 else 0.0


def get_average_trade_size(
    trades: List[Trade]
) -> float:
    """
    Calculate the average trade size based on the amount
    and open price of each trade.

    Args:
        trades (List[Trade]): List of Trade objects.

    Returns:
        float: The average trade size.
    """

    if trades is None:
        return 0.0

    total_trade_size = 0.0

    for trade in trades:
        total_trade_size += trade.amount * trade.open_price

    number_of_trades = get_number_of_trades(trades)
    return total_trade_size / number_of_trades if number_of_trades > 0 else 0.0


def get_average_trade_return(trades: List[Trade]) -> Tuple[float, float]:
    """
    Calculate the average return (absolute PnL) and
    average return percentage (per trade) of closed trades.
    """
    if not trades or len(trades) == 0:
        return 0.0, 0.0

    closed_trades = [t for t in trades if TradeStatus.CLOSED.equals(t.status)]

    if not closed_trades:
        return 0.0, 0.0

    total_return = sum(t.net_gain_absolute for t in closed_trades)
    average_return = total_return / len(closed_trades)

    percentage_returns = [
        (t.net_gain_absolute / t.cost) for t in closed_trades if t.cost > 0
    ]
    average_return_percentage = (
        sum(percentage_returns) / len(percentage_returns)
        if percentage_returns else 0.0
    )

    return average_return, average_return_percentage


def get_current_average_trade_return(
    trades: List[Trade]
) -> Tuple[float, float]:
    """
    Calculate the average return (absolute PnL) and
    average return percentage (per trade) of closed and open trades.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Tuple[float, float]: The average return
        percentage of the average return
    """
    if not trades or len(trades) == 0:
        return 0.0, 0.0

    total_return = sum(t.net_gain_absolute for t in trades)
    average_return = total_return / len(trades)

    percentage_returns = [
        (t.net_gain_absolute / t.cost) for t in trades if t.cost > 0
    ]
    average_return_percentage = (
        sum(percentage_returns) / len(percentage_returns)
        if percentage_returns else 0.0
    )

    return average_return, average_return_percentage


def get_average_trade_gain(trades: List[Trade]) -> Tuple[float, float]:
    """
    Calculate the average gain from a list of closed trades.

    The average gain is calculated as the mean of all positive returns.
    Open trades are ignored; see get_current_average_trade_gain.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Tuple[float, float]: The average gain and average gain percentage
    """
    if trades is None or len(trades) == 0:
        return 0.0, 0.0

    trades = [t for t in trades if TradeStatus.CLOSED.equals(t.status)]
    gains = [t.net_gain_absolute for t in trades if t.net_gain_absolute > 0]

    if not gains:
        return 0.0, 0.0

    average_gain = sum(gains) / len(gains)

    # Updated percentage calculation to match other functions
    percentage_returns = [
        (t.net_gain_absolute / t.cost) for t in trades
        if t.net_gain_absolute > 0 and t.cost > 0
    ]
    average_gain_percentage = (
        sum(percentage_returns) / len(percentage_returns)
        if percentage_returns else 0.0
    )

    return average_gain, average_gain_percentage


def get_current_average_trade_gain(trades: List[Trade]) -> Tuple[float, float]:
    """
    Calculate the average gain from a list of trades,
    including both closed and open trades.

    The average gain is calculated as the mean of all positive returns.

    Args:
        trades (List[Trade]): List of trades.
    Returns:
        Tuple[float, float]: The average gain and average gain percentage
    """
    if trades is None or len(trades) == 0:
        return 0.0, 0.0

    gains = [t.net_gain_absolute for t in trades if t.net_gain_absolute > 0]

    if not gains:
        return 0.0, 0.0

    average_gain = sum(gains) / len(gains)

    # Updated percentage calculation to match other functions
    percentage_returns = [
        (t.net_gain_absolute / t.cost) for t in trades
        if t.net_gain_absolute > 0 and t.cost > 0
    ]
    average_gain_percentage = (
        sum(percentage_returns) / len(percentage_returns)
        if percentage_returns else 0.0
    )

    return average_gain, average_gain_percentage


def get_average_trade_loss(trades: List[Trade]) -> Tuple[float, float]:
    """
    Calculate the average loss from a list of trades.

    The average loss is calculated as the mean of all negative returns.

    Args:
        trades (List[Trade]): List of trades.
    Returns:
        Tuple[float, float]: The average loss
        percentage of the average loss
    """
    if trades is None or len(trades) == 0:
        return 0.0, 0.0

    closed_trades = [t for t in trades if TradeStatus.CLOSED.equals(t.status)]
    losing_trades = [t for t in closed_trades if t.net_gain < 0]

    if not losing_trades or len(losing_trades) == 0:
        return 0.0, 0.0

    losses = [t.net_gain_absolute for t in losing_trades]
    average_loss = sum(losses) / len(losses)
    percentage_returns = [
        (t.net_gain_absolute / t.cost) for t in losing_trades if t.cost > 0
    ]
    average_return_percentage = (
        sum(percentage_returns) / len(percentage_returns)
        if percentage_returns else 0.0
    )
    return average_loss, average_return_percentage


def get_current_average_trade_loss(
    trades: List[Trade]
) -> Tuple[float, float]:
    """
    Calculate the average loss from a list of trades,
    including both closed and open trades.

    The average loss is calculated as the mean of all negative returns.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Tuple[float, float]: The average loss
        percentage of the average loss
    """
    if trades is None or len(trades) == 0:
        return 0.0, 0.0

    losing_trades = [t for t in trades if t.net_gain_absolute < 0]

    if not losing_trades or len(losing_trades) == 0:
        return 0.0, 0.0

    losses = [t.net_gain_absolute for t in losing_trades]
    average_loss = sum(losses) / len(losses)
    percentage_returns = [
        (t.net_gain_absolute / t.cost) for t in losing_trades if t.cost > 0
    ]
    average_return_percentage = (
        sum(percentage_returns) / len(percentage_returns)
        if percentage_returns else 0.0
    )
    return average_loss, average_return_percentage


def get_median_trade_return(trades: List[Trade]) -> Tuple[float, float]:
    """
    Calculate the median return from a list of trades.

    The median return is calculated as the median of the returns of
    closed trades.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Tuple[float, float]: The median return
        percentage of the median return
    """

    return get_current_median_trade_return(
        [t for t in trades or [] if TradeStatus.CLOSED.equals(t.status)]
    )


def get_current_median_trade_return(
    trades: List[Trade]
) -> Tuple[float, float]:
    """
    Calculate the median return (absolute PnL) and median return
    percentage (per trade) of closed and open trades.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Tuple[float, float]: The median return
        percentage of the median return
    """
    if not trades:
        return 0.0, 0.0

    median_return = median(t.net_gain_absolute for t in trades)
    percentages = [t.net_gain_absolute / t.cost for t in trades if t.cost > 0]
    percentage = median(percentages) if percentages else 0.0
    return median_return, percentage


def get_best_trade(trades: List[Trade]) -> Trade:
    """
    Get the closed trade with the highest realized net gain.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Trade: The trade with the highest net gain.
    """

    closed = (t for t in trades or [] if TradeStatus.CLOSED.equals(t.status))
    return max(closed, key=lambda t: t.net_gain, default=None)


def get_worst_trade(trades: List[Trade]) -> Trade:
    """
    Get the closed trade with the lowest realized net gain.

    Args:
        trades (List[Trade]): List of trades.

    Returns:
        Trade: The trade with the lowest net gain.
    """

    closed = (t for t in trades or [] if TradeStatus.CLOSED.equals(t.status))
    return min(closed, key=lambda t: t.net_gain, default=None)


def get_average_win_duration(trades: List[Trade]) -> float:
    """
    Calculate the average duration of winning (positive net_gain)
    closed trades in hours.
    """
    if not trades:
        return 0.0

    total, count = 0.0, 0
    for t in trades:
        if TradeStatus.CLOSED.equals(t.status) and t.net_gain > 0:
            total += (t.closed_at - t.opened_at).total_seconds() / 3600
            count += 1
    return total / count if count > 0 else 0.0


def get_average_loss_duration(trades: List[Trade]) -> float:
    """
    Calculate the average duration of losing (negative net_gain)
    closed trades in hours.
    """
    if not trades:
        return 0.0

    total, count = 0.0, 0
    for t in trades:
        if TradeStatus.CLOSED.equals(t.status) and t.net_gain <= 0:
            total += (t.closed_at - t.opened_at).total_seconds() / 3600
            count += 1
    return total / count if count > 0 else 0.0


def get_max_consecutive_wins(trades: List[Trade]) -> int:
    """
    Calculate the maximum number of consecutive winning trades.

    Args:
        trades: List of Trade objects.

    Returns:
        int: The longest winning streak.
    """
    if not trades:
        return 0

    closed = sorted(
        [t for t in trades if TradeStatus.CLOSED.equals(t.status)],
        key=lambda t: t.closed_at
    )
    max_streak, streak = 0, 0
    for t in closed:
        if t.net_gain_absolute > 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    return max_streak


def get_max_consecutive_losses(trades: List[Trade]) -> int:
    """
    Calculate the maximum number of consecutive losing trades.

    Args:
        trades: List of Trade objects.

    Returns:
        int: The longest losing streak.
    """
    if not trades:
        return 0

    closed = sorted(
        [t for t in trades if TradeStatus.CLOSED.equals(t.status)],
        key=lambda t: t.closed_at
    )
    max_streak, streak = 0, 0
    for t in closed:
        if t.net_gain_absolute <= 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    return max_streak
