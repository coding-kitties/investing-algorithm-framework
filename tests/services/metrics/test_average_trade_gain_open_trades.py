from datetime import datetime, timezone
from unittest import TestCase

from investing_algorithm_framework.domain import Trade
from investing_algorithm_framework.services.metrics.trades import (
    get_average_trade_gain, get_current_average_trade_gain,
)


def _trade(trade_id, status, net_gain, last_reported_price, remaining):
    opened_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return Trade(
        id=trade_id,
        orders=[],
        target_symbol="BTC",
        trading_symbol="EUR",
        closed_at=opened_at if status == "CLOSED" else None,
        opened_at=opened_at,
        open_price=100,
        amount=10,
        available_amount=remaining,
        cost=1000,
        remaining=remaining,
        filled_amount=10,
        status=status,
        net_gain=net_gain,
        last_reported_price=last_reported_price,
    )


class TestAverageTradeGainOpenTrades(TestCase):

    def setUp(self):
        self.trades = [
            _trade(1, "CLOSED", 100, 110, 0),
            _trade(2, "CLOSED", 300, 130, 0),
            # Open at the end of the backtest: unrealized +1000
            _trade(3, "OPEN", 0, 200, 10),
        ]

    def test_average_trade_gain_ignores_open_trades(self):
        absolute, percentage = get_average_trade_gain(self.trades)
        self.assertAlmostEqual(absolute, 200.0)
        self.assertAlmostEqual(percentage, 0.2)

    def test_current_average_trade_gain_still_includes_open_trades(self):
        absolute, percentage = get_current_average_trade_gain(self.trades)
        self.assertAlmostEqual(absolute, 1400 / 3)
        self.assertAlmostEqual(percentage, 1.4 / 3)
