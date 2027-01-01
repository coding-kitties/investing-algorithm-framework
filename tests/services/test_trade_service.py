from unittest.mock import patch
from datetime import datetime, timezone
from investing_algorithm_framework import PortfolioConfiguration, \
    MarketCredential, OrderStatus, TradeStatus, OrderSide
from tests.resources import TestBase


def _now():
    return datetime.now(tz=timezone.utc)


class TestTradeService(TestBase):
    storage_repo_type = "pandas"
    market_credentials = [
        MarketCredential(
            market="binance",
            api_key="api_key",
            secret_key="secret_key",
        )
    ]
    portfolio_configurations = [
        PortfolioConfiguration(
            market="binance",
            trading_symbol="EUR"
        )
    ]
    external_balances = {
        "EUR": 1000
    }

    def test_create_trade_at_fill_with_zero_fill_returns_none(self):
        # v9.0 (#431) — trades are no longer created eagerly for unfilled
        # buy orders. create_trade_at_fill returns None for fill_amount <= 0.
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": "CREATED",
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 0, 0.24262, _now()
        )
        self.assertIsNone(trade)

    def test_create_trade_at_fill_with_partial_fill(self):
        # v9.0 (#431) — each fill event produces one trade with
        # amount == fill_amount, remaining always 0.
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 1000,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": OrderStatus.OPEN.value,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 1000, 0.24262, _now()
        )
        self.assertEqual("ADA", trade.target_symbol)
        self.assertEqual("EUR", trade.trading_symbol)
        self.assertEqual(1000, trade.amount)
        self.assertEqual(1000, trade.filled_amount)
        self.assertEqual(1000, trade.available_amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0.24262, trade.open_price)
        self.assertIsNotNone(trade.opened_at)
        self.assertIsNone(trade.closed_at)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)

        buy_order = order_repository.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 10,
                "filled": 5,
                "remaining": 5,
                "order_side": "BUY",
                "price": 6,
                "order_type": "LIMIT",
                "status": OrderStatus.OPEN.value,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 5, 6, _now()
        )
        self.assertEqual("DOT", trade.target_symbol)
        self.assertEqual("EUR", trade.trading_symbol)
        self.assertEqual(5, trade.amount)
        self.assertEqual(5, trade.available_amount)
        self.assertEqual(5, trade.filled_amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(6, trade.open_price)
        self.assertIsNotNone(trade.opened_at)
        self.assertIsNone(trade.closed_at)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)

    def test_create_trade_at_fill_with_full_fill(self):
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 2004,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": "OPEN",
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 2004, 0.24262, _now()
        )
        self.assertEqual("ADA", trade.target_symbol)
        self.assertEqual("EUR", trade.trading_symbol)
        self.assertEqual(2004, trade.amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(2004, trade.available_amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0.24262, trade.open_price)
        self.assertIsNotNone(trade.opened_at)
        self.assertIsNone(trade.closed_at)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)

    def test_create_trade_at_fill_with_rejected_order_returns_none(self):
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": OrderStatus.REJECTED.value,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 100, 0.24262, _now()
        )
        self.assertIsNone(trade)

    def test_create_trade_at_fill_with_canceled_order_returns_none(self):
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": "CANCELED",
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 100, 0.24262, _now()
        )
        self.assertIsNone(trade)

    def test_create_trade_at_fill_with_expired_order_returns_none(self):
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 2004,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": "EXPIRED",
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 100, 0.24262, _now()
        )
        self.assertIsNone(trade)

    def test_update_trade_with_filled_buy_order(self):
        # v9.0 (#431) - trades are created at fill time. A single fill
        # for the full order amount produces one trade with
        # amount == filled_amount and remaining 0.
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 2004,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": OrderStatus.CLOSED.value,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = trade_service.create_trade_at_fill(
            buy_order, 2004, 0.24262, _now()
        )
        self.assertEqual("ADA", trade.target_symbol)
        self.assertEqual("EUR", trade.trading_symbol)
        self.assertEqual(2004, trade.amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(2004, trade.available_amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0.24262, trade.open_price)
        self.assertIsNone(trade.closed_at)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)

    def test_update_trade_with_existing_buy_order(self):
        # v9.0 (#431) \u2014 multiple partial fills now produce one trade
        # per fill event (instead of growing a single trade).
        order_repository = self.app.container.order_repository()
        buy_order = order_repository.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 1000,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": OrderStatus.OPEN.value,
            }
        )
        order_id = buy_order.id
        trade_service = self.app.container.trade_service()
        first_trade = trade_service.create_trade_at_fill(
            buy_order, 1000, 0.24262, _now()
        )
        self.assertEqual(1000, first_trade.amount)
        self.assertEqual(1000, first_trade.filled_amount)
        self.assertEqual(0, first_trade.remaining)

        buy_order = order_repository.get(order_id)
        buy_order = order_repository.update(
            buy_order.id,
            {
                "status": OrderStatus.CLOSED.value,
                "filled": 2004,
            }
        )
        second_trade = trade_service.create_trade_at_fill(
            buy_order, 1004, 0.24262, _now()
        )
        self.assertEqual(1004, second_trade.amount)
        self.assertEqual(1004, second_trade.filled_amount)
        self.assertEqual(0, second_trade.remaining)

        # The order now has two trades linked to it (one per fill).
        trades = trade_service.get_all({"order_id": order_id})
        self.assertEqual(2, len(trades))
        self.assertEqual(
            2004, sum(t.amount for t in trades)
        )

    def test_update_trade_with_existing_buy_order_and_partialy_closed(self):
        # v9.0 (#431) \u2014 each partial fill of a buy order produces a
        # separate trade. After two fills we expect two trades whose
        # amounts sum to the total filled quantity.
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "portfolio_id": 1,
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "order_side": "BUY",
                "price": 0.24262,
                "order_type": "LIMIT",
                "status": "CREATED",
            }
        )

        order_service.update(
            buy_order.id,
            {
                "status": OrderStatus.OPEN.value,
                "filled": 1000,
                "remaining": 1004,
            }
        )

        order_id = buy_order.id
        trade_service = self.app.container.trade_service()
        trades = trade_service.get_all({"order_id": order_id})
        self.assertEqual(1, len(trades))
        first_trade = trades[0]
        self.assertEqual("ADA", first_trade.target_symbol)
        self.assertEqual("EUR", first_trade.trading_symbol)
        self.assertEqual(1000, first_trade.amount)
        self.assertEqual(1000, first_trade.filled_amount)
        self.assertEqual(1000, first_trade.available_amount)
        self.assertEqual(0, first_trade.remaining)
        self.assertEqual(0.24262, first_trade.open_price)
        self.assertIsNotNone(first_trade.opened_at)
        self.assertIsNone(first_trade.closed_at)
        self.assertEqual(TradeStatus.OPEN.value, first_trade.status)

        buy_order = order_service.get(order_id)
        buy_order = order_service.update(
            buy_order.id,
            {
                "status": OrderStatus.OPEN.value,
                "filled": 1500,
                "remaining": 504,
            }
        )
        trades = trade_service.get_all({"order_id": order_id})
        self.assertEqual(2, len(trades))
        self.assertEqual(1500, sum(t.amount for t in trades))
        self.assertTrue(all(t.remaining == 0 for t in trades))
        self.assertTrue(
            all(t.open_price == 0.24262 for t in trades)
        )

    def test_close_trades(self):
        portfolio = self.app.context.get_portfolio()
        order_service = self.app.container.order_service()
        order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        order_id = order.id
        trade_service = self.app.container.trade_service()

        # Fill the buy order
        order_service.update(
            order_id,
            {
                "status": OrderStatus.CLOSED.value,
                "filled": 2004,
                "remaining": 0
            }
        )

        # Check that the trade was updated
        trade = trade_service.find(
            {"target_symbol": "ADA", "trading_symbol": "EUR"}
        )
        trade_id = trade.id
        self.assertEqual(2004, trade.amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(2004, trade.available_amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertEqual(1, len(trade.orders))

        # Create a sell order
        sell_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "SELL",
                "price": 0.3,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        sell_order_id = sell_order.id

         # Check that the trade was updated and that the trade has
         # nothing remaining
        trade = trade_service.get(trade_id)
        self.assertEqual(2004, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0, trade.available_amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(0, trade.net_gain)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertEqual(2, len(trade.orders))

        # Fill the sell order
        order_service.update(
            sell_order_id,
            {
                "status": OrderStatus.CLOSED.value,
                "filled": 2004,
                "remaining": 0
            }
        )

        # Check that the trade was updated
        trade = trade_service.get(trade_id)
        self.assertEqual(2004, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0, trade.available_amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(TradeStatus.CLOSED.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertAlmostEqual(2004 * 0.3 - 2004 * 0.2, trade.net_gain)
        self.assertEqual(2, len(trade.orders))

    def test_active_trade_after_canceling_close_trades(self):
        portfolio = self.app.context.get_portfolio()
        order_service = self.app.container.order_service()
        order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        order_id = order.id
        trade_service = self.app.container.trade_service()

        # Fill the buy order
        order_service.update(
            order_id,
            {
                "status": OrderStatus.CLOSED.value,
                "filled": 2004,
                "remaining": 0
            }
        )

        # Check that the trade was updated
        trade = trade_service.find(
            {"target_symbol": "ADA", "trading_symbol": "EUR"}
        )
        trade_id = trade.id
        self.assertEqual(2004, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(2004, trade.available_amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertEqual(1, len(trade.orders))

        # Create a sell order
        sell_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "SELL",
                "price": 0.3,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        sell_order_id = sell_order.id

         # Check that the trade was updated and that the trade has
         # nothing remaining
        trade = trade_service.get(trade_id)
        self.assertEqual(2004, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0, trade.available_amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)
        self.assertEqual(0, trade.net_gain)
        self.assertEqual(0.2, trade.open_price)
        self.assertEqual(2, len(trade.orders))

        # Cancel the sell order
        order_service.update(
            sell_order_id,
            {
                "status": OrderStatus.CANCELED.value,
            }
        )

         # Check that the trade was updated
        trade = trade_service.get(trade_id)
        self.assertEqual(2004, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(2004, trade.available_amount)
        self.assertEqual(2004, trade.filled_amount)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertAlmostEqual(0, trade.net_gain)
        self.assertEqual(2, len(trade.orders))

    def test_close_trades_with_no_open_trades(self):
        portfolio = self.app.context.get_portfolio()
        order_service = self.app.container.order_service()
        order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2004,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )

        with self.assertRaises(Exception) as context:
            order_service.create(
                {
                    "target_symbol": "ADA",
                    "trading_symbol": "EUR",
                    "amount": 2004,
                    "filled": 0,
                    "order_side": "SELL",
                    "price": 0.3,
                    "order_type": "LIMIT",
                    "status": "CREATED",
                    "portfolio_id": portfolio.id,
                }
            )

        self.assertIn(
            "Order amount 2004 is larger then amount of open position 0.0",
            str(context.exception)
        )

    def test_close_trades_with_multiple_trades(self):
        portfolio = self.app.context.get_portfolio()
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2000,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        order_one_id = buy_order.id
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.25,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        order_two_id = buy_order.id
        orders = order_service.get_all({
            "target_symbol": "ADA",
            "trading_symbol": "EUR",
            "portfolio_id": portfolio.id
        })

        # v9.0 (#431) - trades are created at fill time. Fill both buy
        # orders first so the trade assertions below hold.
        for order in orders:
            order_service.update(
                order.id,
                {
                    "status": OrderStatus.CLOSED.value,
                    "filled": order.amount,
                    "remaining": 0
                }
            )

        # There should be two trades for the two buy orders
        trade_service = self.app.container.trade_service()
        self.assertEqual(2, len(trade_service.get_all()))
        self.assertEqual(1, len(trade_service.get_all({"order_id": order_one_id})))
        self.assertEqual(1, len(trade_service.get_all({"order_id": order_two_id})))

        # Update the buy order to closed
        order_service = self.app.container.order_service()

        self.assertEqual(2, len(trade_service.get_all()))
        self.assertEqual(1, len(trade_service.get_all(
            {"order_id": order_one_id})))
        self.assertEqual(1, len(trade_service.get_all(
            {"order_id": order_two_id})))

        # Check that the trade was updated
        trade_service = self.app.container.trade_service()
        self.assertEqual(2, len(trade_service.get_all()))
        trades = trade_service.get_all(
            {"target_symbol": "ADA", "trading_symbol": "EUR"}
        )


        for t in trades:
            self.assertNotEqual(0, t.amount)
            self.assertEqual(t.amount, t.filled_amount)
            self.assertEqual(t.available_amount, t.amount)
            self.assertEqual(TradeStatus.OPEN.value, t.status)
            self.assertEqual(1, len(t.orders))

        sell_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 3000,
                "filled": 0,
                "order_side": "SELL",
                "price": 0.3,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        sell_order_id = sell_order.id
        trade_service = self.app.container.trade_service()
        self.assertEqual(2, len(trade_service.get_all()))
        trades = trade_service.get_all(
            {"target_symbol": "ADA", "trading_symbol": "EUR"}
        )

        for t in trades:
            self.assertNotEqual(0, t.amount)
            self.assertEqual(0, t.remaining)
            self.assertEqual(t.amount, t.filled_amount)
            self.assertEqual(0, t.available_amount)
            self.assertEqual(TradeStatus.OPEN.value, t.status)
            self.assertEqual(2, len(t.orders))
            self.assertEqual(0, t.net_gain)

        order_service.update(
            sell_order_id,
            {
                "status": OrderStatus.CLOSED.value,
                "filled": sell_order.amount,
                "remaining": 0
            }
        )

        trade_service = self.app.container.trade_service()
        self.assertEqual(2, len(trade_service.get_all()))
        trades = trade_service.get_all(
            {"target_symbol": "ADA", "trading_symbol": "EUR"}
        )

        self.assertEqual(2, len(trades))

        for t in trades:
            self.assertNotEqual(0, t.amount)
            self.assertNotEqual(t.amount, t.available_amount)
            self.assertEqual(0, t.remaining)
            self.assertEqual(t.amount, t.filled_amount)
            self.assertEqual(TradeStatus.CLOSED.value, t.status)
            self.assertEqual(2, len(t.orders))
            self.assertEqual(0, t.remaining)
            self.assertNotEqual(0, t.net_gain)

        trade = trade_service.find({"order_id": order_one_id})
        self.assertEqual(200, trade.net_gain)

        trade = trade_service.find({"order_id": order_two_id})
        self.assertEqual(50, trade.net_gain)

    def test_close_trades_with_partailly_filled_buy_order(self):
        portfolio = self.app.context.get_portfolio()
        order_service = self.app.container.order_service()
        order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 2000,
                "filled": 0,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )
        order_id = order.id
        order_service.update(
            order.id,
            {
                "status": OrderStatus.OPEN.value,
                "filled": order.amount / 2,
                "remaining": order.amount / 2,
            }
        )

        # v9.0 (#431) - each fill produces one trade. The partial fill
        # above creates exactly one trade for 1000 units, remaining 0.
        trade_service = self.app.container.trade_service()
        trade = trade_service.find({"order_id": order_id})
        self.assertEqual(1000, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(1000, trade.filled_amount)
        self.assertEqual(1000, trade.available_amount)
        self.assertEqual(TradeStatus.OPEN.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertEqual(1, len(trade.orders))

        order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "filled": 0,
                "order_side": "SELL",
                "price": 0.3,
                "order_type": "LIMIT",
                "status": "CREATED",
                "portfolio_id": portfolio.id,
            }
        )

        order_service.update(
            order.id,
            {
                "status": OrderStatus.CLOSED.value,
                "filled": 1000,
                "remaining": 0,
            }
        )
        trade = trade_service.find({"order_id": order_id})
        self.assertEqual(1000, trade.amount)
        self.assertEqual(0, trade.remaining)
        self.assertEqual(0, trade.available_amount)
        self.assertEqual(1000, trade.filled_amount)
        self.assertEqual(TradeStatus.CLOSED.value, trade.status)
        self.assertEqual(0.2, trade.open_price)
        self.assertAlmostEqual(1000 * 0.3 - 1000 * 0.2, trade.net_gain)
        self.assertEqual(2, len(trade.orders))

    def test_trade_closing_winning_trade(self):
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        updated_buy_order = order_service.update(
            buy_order.id,
            {
                "status": "CLOSED",
                "filled": 1000,
                "remaining": 0,
            }
        )
        self.assertEqual(updated_buy_order.amount, 1000)
        self.assertEqual(updated_buy_order.filled, 1000)
        self.assertEqual(updated_buy_order.remaining, 0)

        trade = self.app.container.trade_service().find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(trade.status, "OPEN")
        self.assertEqual(trade.amount, 1000)
        self.assertEqual(trade.available_amount, 1000)
        self.assertEqual(trade.remaining, 0)
        self.assertEqual(trade.filled_amount, 1000)
        self.assertEqual(trade.open_price, 0.2)

        # Create a sell order with a higher price
        sell_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "order_side": "SELL",
                "price": 0.3,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        self.assertEqual(0.3, sell_order.get_price())
        updated_sell_order = order_service.update(
            sell_order.id,
            {
                "status": "CLOSED",
                "filled": 1000,
                "remaining": 0,
            }
        )
        self.assertEqual(0.3, updated_sell_order.get_price())
        self.assertEqual(updated_sell_order.amount, 1000)
        self.assertEqual(updated_sell_order.filled, 1000)
        self.assertEqual(updated_sell_order.remaining, 0)

        trade = self.app.container.trade_service().find(
            {"order_id": buy_order.id}
        )

        self.assertEqual(100.0, trade.net_gain)
        self.assertEqual(trade.status, "CLOSED")
        self.assertEqual(trade.amount, 1000)
        self.assertEqual(trade.available_amount, 0)
        self.assertEqual(trade.remaining, 0)
        self.assertEqual(trade.filled_amount, 1000)
        self.assertIsNotNone(trade.closed_at)

    def test_add_stop_loss_to_trade(self):
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order.id,
            {
                "status": "CLOSED",
                "filled": 1000,
                "remaining": 0,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = self.app.container.trade_service().find(
            {"order_id": buy_order.id}
        )
        stop_loss = trade_service.add_stop_loss(
            trade,
            10,
            False,
            sell_percentage=50,
        )

        self.assertIsNotNone(stop_loss)
        self.assertIsNotNone(stop_loss.id)
        self.assertTrue(stop_loss.active)
        self.assertFalse(stop_loss.triggered)
        self.assertIsNone(stop_loss.triggered_at)
        self.assertIsNotNone(stop_loss.created_at)
        self.assertIsNone(stop_loss.updated_at)
        self.assertIsNotNone(stop_loss.stop_loss_price)
        self.assertIsNotNone(stop_loss.high_water_mark)
        self.assertEqual(10, stop_loss.percentage)
        self.assertFalse(stop_loss.trailing)
        self.assertEqual(50, stop_loss.sell_percentage)

        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(1, len(trade.stop_losses))
        trade_service.add_stop_loss(
            trade,
            10,
            False,
            sell_percentage=50,
        )
        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(2, len(trade.stop_losses))

    def test_add_stop_loss_to_trade_with_already_reached_sell_percentage(self):
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order.id,
            {
                "status": "CLOSED",
                "filled": 1000,
                "remaining": 0,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = self.app.container.trade_service().find(
            {"order_id": buy_order.id}
        )
        stop_loss = trade_service.add_stop_loss(
            trade,
            10,
            False,
            sell_percentage=50,
        )

        self.assertIsNotNone(stop_loss)
        self.assertIsNotNone(stop_loss.id)
        self.assertTrue(stop_loss.active)
        self.assertFalse(stop_loss.triggered)
        self.assertIsNone(stop_loss.triggered_at)
        self.assertIsNotNone(stop_loss.created_at)
        self.assertIsNone(stop_loss.updated_at)
        self.assertIsNotNone(stop_loss.stop_loss_price)
        self.assertIsNotNone(stop_loss.high_water_mark)
        self.assertEqual(10, stop_loss.percentage)
        self.assertFalse(stop_loss.trailing)
        self.assertEqual(50, stop_loss.sell_percentage)

        trade = trade_service.find({"order_id": buy_order.id})
        self.assertEqual(1, len(trade.stop_losses))
        trade_service.add_stop_loss(
            trade,
            10,
            False,
            sell_percentage=50,
        )
        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(2, len(trade.stop_losses))

        with self.assertRaises(Exception) as context:
            trade_service.add_stop_loss(
                trade,
                10,
                False,
                sell_percentage=50,
            )

        self.assertEqual(
            "Combined sell percentages of stop losses belonging "
            "to trade exceeds 100.",
            str(context.exception)
        )
        self.assertEqual(2, len(trade.stop_losses))

    def test_add_take_profit_to_trade(self):
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order.id,
            {
                "status": "CLOSED",
                "filled": 1000,
                "remaining": 0,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = self.app.container.trade_service().find(
            {"order_id": buy_order.id}
        )
        take_profit = trade_service.add_take_profit(
            trade,
            10,
            False,
            sell_percentage=50,
        )

        self.assertIsNotNone(take_profit)
        self.assertIsNotNone(take_profit.id)
        self.assertTrue(take_profit.active)
        self.assertFalse(take_profit.triggered)
        self.assertIsNone(take_profit.triggered_at)
        self.assertIsNotNone(take_profit.created_at)
        self.assertIsNone(take_profit.updated_at)
        self.assertIsNotNone(take_profit.take_profit_price)
        self.assertIsNone(take_profit.high_water_mark)
        self.assertEqual(10, take_profit.percentage)
        self.assertFalse(take_profit.trailing)
        self.assertEqual(50, take_profit.sell_percentage)

        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(1, len(trade.take_profits))
        trade_service.add_take_profit(
            trade,
            10,
            False,
            sell_percentage=50,
        )
        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(2, len(trade.take_profits))

    def test_add_take_profit_to_trade_with_already_reached_percentage(self):
        order_service = self.app.container.order_service()
        buy_order = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 1000,
                "order_side": "BUY",
                "price": 0.2,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order.id,
            {
                "status": "CLOSED",
                "filled": 1000,
                "remaining": 0,
            }
        )
        trade_service = self.app.container.trade_service()
        trade = self.app.container.trade_service().find(
            {"order_id": buy_order.id}
        )
        trade_service.add_take_profit(
            trade,
            10,
            False,
            sell_percentage=50,
        )
        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(1, len(trade.take_profits))
        trade_service.add_take_profit(
            trade,
            10,
            False,
            sell_percentage=50,
        )
        trade = trade_service.find(
            {"order_id": buy_order.id}
        )
        self.assertEqual(2, len(trade.take_profits))

        with self.assertRaises(Exception) as context:
            trade_service.add_take_profit(
                trade,
                10,
                False,
                sell_percentage=50,
            )

        self.assertEqual(
            "Combined sell percentages of stop losses belonging "
            "to trade exceeds 100.",
            str(context.exception)
        )
        self.assertEqual(2, len(trade.take_profits))

    def test_get_triggered_stop_loss_orders(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct
        """
        order_service = self.app.container.order_service()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.stop_losses))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        stop_loss_two = trade_service.add_stop_loss(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertEqual(1, len(trade_two.stop_losses))
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 17,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 7,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        order_service.check_pending_orders()
        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(2, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])

            if "DOT" == order_data["target_symbol"]:
                self.assertEqual(7, order_data["price"])
                self.assertEqual(5, order_data["amount"])

            else:
                self.assertEqual(17, order_data["price"])
                self.assertEqual(15, order_data["amount"])

    def test_get_triggered_stop_loss_orders_with_unfilled_order(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR. This is order does not get filled.
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct. Only 1
            order should be created for ADA, given that the dot order was
            not filled.
        """
        order_service = self.app.container.order_service()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "status": "CLOSED",
                "filled": 20,
                "remaining": 0,
            }
        )
        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.stop_losses))

        # This order should not be filled!
        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )

        # v9.0 (#431) — no trade exists yet for the unfilled buy. Queue
        # the stop-loss rule on the order so it would be materialised
        # if a fill ever arrives.
        self.app.context.add_stop_loss(
            order=buy_order_two,
            percentage=10,
            trailing=True,
            sell_percentage=25,
        )
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 17,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(1, len(sell_order_data))

        # Filter out the item with the target symbol "ADA"
        ada_sell_order_data = [
            order_data for order_data in sell_order_data
            if order_data["target_symbol"] == "ADA"
        ]
        ada_sell_order_data = ada_sell_order_data[0]
        self.assertEqual("SELL", ada_sell_order_data["order_side"])
        self.assertEqual("EUR", ada_sell_order_data["trading_symbol"])
        self.assertEqual(1, ada_sell_order_data["portfolio_id"])
        self.assertEqual("LIMIT", ada_sell_order_data["order_type"])
        self.assertEqual(17, ada_sell_order_data["price"])
        self.assertEqual(15, ada_sell_order_data["amount"])

        dot_sell_order_data = [
            order_data for order_data in sell_order_data
            if order_data["target_symbol"] == "DOT"
        ]
        self.assertEqual(len(dot_sell_order_data), 0)

    def test_get_triggered_stop_loss_orders_with_cancelled_order(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct
        9. Cancel the the dot order
        10. Cancel the ada order after partially filling it with amount 5
        11. Check that the stop losses are active again and partially filled
             or entirely filled back.
        """
        order_service = self.app.container.order_service()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.check_pending_orders()

        # Check that the position costs are correctly updated
        ada_position = self.app.container.position_service().find(
            {"symbol": "ADA", "portfolio_id": 1}
        )
        # 20 * 20 = 400
        self.assertEqual(400, ada_position.cost)

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.stop_losses))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.check_pending_orders()

        dot_position = self.app.container.position_service().find(
            {"symbol": "DOT", "portfolio_id": 1}
        )
        # 20 * 10 = 200
        self.assertEqual(200, dot_position.cost)

        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        stop_loss_two = trade_service.add_stop_loss(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertEqual(1, len(trade_two.stop_losses))
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 17,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 7,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(2, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])

            if "DOT" == order_data["target_symbol"]:
                self.assertEqual(7, order_data["price"])
                self.assertEqual(5, order_data["amount"])

            else:
                self.assertEqual(17, order_data["price"])
                self.assertEqual(15, order_data["amount"])

        for order_data in sell_order_data:
            order_service.create(order_data)

        ada_sell_order = order_service.find({
            "target_symbol": "ADA",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })

        dot_sell_order = order_service.find({
            "target_symbol": "DOT",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })

        dot_trade = trade_service.find(
            {"order_id": buy_order_two.id}
        )
        ada_trade = trade_service.find(
            {"order_id": buy_order_one.id}
        )

        self.assertEqual(2, len(ada_trade.orders))
        self.assertEqual(5, ada_trade.available_amount)
        self.assertEqual(20, ada_trade.amount)

        self.assertEqual(2, len(dot_trade.orders))
        self.assertEqual(15, dot_trade.available_amount)
        self.assertEqual(20, dot_trade.amount)

        # Update the ada order to be partially filled
        order_service.update(
            object_id=ada_sell_order.id,
            data={
                "filled": 5,
                "remaining": 10,
                "status": OrderStatus.CANCELED.value,
            }
        )

        # Cancel the dot order
        order_service.update(
            object_id=dot_sell_order.id,
            data={
                "status": OrderStatus.CANCELED.value,
            }
        )

        # Check that the positions are correctly updated with amount and cost
        dot_position = self.app.container.position_service().find(
            {"symbol": "DOT", "portfolio_id": 1}
        )
        # Position cost should be 200, since the order was not filled
        self.assertEqual(200, dot_position.cost)
        self.assertEqual(20, dot_position.amount)

        ada_position = self.app.container.position_service().find(
            {"symbol": "ADA", "portfolio_id": 1}
        )
        # Position cost should be 300, since the order was partially filled
        # with amount 5, 20 * 15 = 300
        self.assertEqual(15, ada_position.amount)
        self.assertEqual(300, ada_position.cost)

        # Check that the dot trade is open, with amount of 20, and net gain
        # of 0, and remaining of 20
        dot_trade = trade_service.find(
            {"order_id": buy_order_two.id}
        )
        self.assertEqual(2, len(ada_trade.orders))
        self.assertEqual(20, dot_trade.amount)
        self.assertEqual(0, dot_trade.net_gain)
        self.assertEqual(20, dot_trade.available_amount)

        ada_trade = trade_service.find(
            {"order_id": buy_order_one.id}
        )
        # Check that the ada trade is open, with amount of 15, and net gain
        # of 5
        self.assertEqual(2, len(ada_trade.orders))
        self.assertEqual(15, ada_trade.available_amount)
        self.assertEqual(20, ada_trade.amount)

        # Check that all stop losses are active again and filled back to
        # correct amount
        stop_losses = ada_trade.stop_losses

        for stop_loss in stop_losses:
            self.assertTrue(stop_loss.active)

            if not stop_loss.trailing:
                self.assertEqual(10, stop_loss.sell_amount)
                self.assertEqual(5, stop_loss.sold_amount)
            else:
                self.assertEqual(5, stop_loss.sell_amount)
                self.assertEqual(0, stop_loss.sold_amount)

        stop_losses = dot_trade.stop_losses

        for stop_loss in stop_losses:
            self.assertTrue(stop_loss.active)
            self.assertEqual(5, stop_loss.sell_amount)
            self.assertEqual(0, stop_loss.sold_amount)

    def test_get_triggered_stop_loss_orders_with_partially_filled_orders(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Fill the ada order with amount 10
        7. Fill the dot order with amount 20
        8. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        9. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        10. Check that the triggered stop loss orders are correct
        # 9. Cancel the the dot order
        # 10. Cancel the ada order after partially filling it with amount 5
        # 11. Check that the stop losses are active again and partially filled
        #      or entirely filled back.
        """
        order_service = self.app.container.order_service()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "OPEN",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "filled": 10,
                "remaining": 0,
            }
        )

        # Check that the position costs are correctly updated
        ada_position = self.app.container.position_service().find(
            {"symbol": "ADA", "portfolio_id": 1}
        )
        # 10 * 20 = 200
        self.assertEqual(200, ada_position.cost)

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.stop_losses))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_two.id,
            {
                "filled": 20,
                "remaining": 0,
            }
        )
        dot_position = self.app.container.position_service().find(
            {"symbol": "DOT", "portfolio_id": 1}
        )
        # 20 * 10 = 200
        self.assertEqual(200, dot_position.cost)

        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        stop_loss_two = trade_service.add_stop_loss(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertEqual(1, len(trade_two.stop_losses))
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 17,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 7,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(2, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])

            if "DOT" == order_data["target_symbol"]:
                self.assertEqual(7, order_data["price"])
                self.assertEqual(5, order_data["amount"])
            else:
                # v9.0 (#431) - the ada trade was created at fill time
                # with amount == 10 (partial fill). SL1 (50%) + SL2
                # (25%) both trigger and combine into one sell order
                # for 7.5 units.
                self.assertEqual(17, order_data["price"])
                self.assertEqual(7.5, order_data["amount"])

        for order_data in sell_order_data:
            order_service.create(order_data)

        ada_sell_order = order_service.find({
            "target_symbol": "ADA",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })

        dot_sell_order = order_service.find({
            "target_symbol": "DOT",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })

        dot_trade = trade_service.find(
            {"order_id": buy_order_two.id}
        )
        ada_trade = trade_service.find(
            {"order_id": buy_order_one.id}
        )

        self.assertEqual(2, len(ada_trade.orders))
        self.assertEqual(2.5, ada_trade.available_amount)
        self.assertEqual(10, ada_trade.amount)
        self.assertEqual("OPEN", ada_trade.status)

        self.assertEqual(2, len(dot_trade.orders))
        self.assertEqual(15, dot_trade.available_amount)
        self.assertEqual(20, dot_trade.amount)

    def test_get_triggered_take_profits_orders(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a take profit with a trailing percentage of 10 and
            sell percentage 25 for the trade.

            The first take profit will trigger at 22 EUR, and the second
            take profit will set its high water mark and take profit price at 22 EUR, and only trigger if the price goes down from take profit price.

        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct
        """
        order_service = self.app.container.order_service()
        trade_take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "status": "CLOSED",
                "filled": 20,
                "remaining": 0,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertIsNone(take_profit_two.take_profit_price)
        self.assertEqual(None, take_profit_two.high_water_mark)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.take_profits))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order_two.id,
            {
                "status": "CLOSED",
                "filled": 20,
                "remaining": 0,
            }
        )
        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        take_profit_three = trade_service.add_take_profit(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertIsNone(take_profit_three.take_profit_price)
        self.assertEqual(1, len(trade_two.take_profits))

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 11,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_take_profit_orders()

        # Only the ada order should be triggered, because its fixed
        self.assertEqual(1, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(22, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 25,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 14,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        # Take profit 2
        take_profit_two = trade_take_profit_repository.get(
            take_profit_two.id
        )
        self.assertEqual(22.5, take_profit_two.take_profit_price)
        self.assertEqual(25, take_profit_two.high_water_mark)
        self.assertEqual(0, take_profit_two.sold_amount)

        # Take profit 3
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )

        self.assertEqual(12.6, take_profit_three.take_profit_price)
        self.assertEqual(14, take_profit_three.high_water_mark)
        self.assertEqual(0, take_profit_three.sold_amount)

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22.4,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 12.5,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(2, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])

            if "DOT" == order_data["target_symbol"]:
                self.assertEqual(12.5, order_data["price"])
                self.assertEqual(5, order_data["amount"])

            else:
                self.assertEqual(22.4, order_data["price"])
                self.assertEqual(5, order_data["amount"])

    def test_get_triggered_take_profits_with_unfilled_order(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR. This is order does not get filled.
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct. Only 1
            order should be created for ADA, given that the dot order was
            not filled.
        """
        order_service = self.app.container.order_service()
        trade_take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "filled": 20,
                "remaining": 0,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        # v9.0 (#431) - the trade is created at fill time with
        # amount == fill_amount.
        self.assertEqual(20, trade_one.amount)
        self.assertEqual(0, trade_one.remaining)
        self.assertEqual("OPEN", trade_one.status)

        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertIsNone(take_profit_two.take_profit_price)
        self.assertEqual(None, take_profit_two.high_water_mark)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.take_profits))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order_two.id,
            {
                "status": "CLOSED",
                "filled": 20,
                "remaining": 0,
            }
        )
        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        take_profit_three = trade_service.add_take_profit(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertIsNone(take_profit_three.take_profit_price)
        self.assertEqual(1, len(trade_two.take_profits))

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 11,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_take_profit_orders()

        # Only the ada order should be triggered, because its fixed
        self.assertEqual(1, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(22, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])

        # Execute the sell orders
        for data in sell_order_data:
            order_service.create(data)

        # Take profit 2
        take_profit_one = trade_take_profit_repository.get(
            take_profit_one.id
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        self.assertEqual(22, take_profit_one.high_water_mark)
        self.assertEqual(10, take_profit_one.sold_amount)

        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        # v9.0 (#431) - buy fully filled at 20; TP1 sells 50% = 10,
        # so 10 remains available.
        self.assertEqual(10, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 25,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 14,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        # Take profit 2
        take_profit_two = trade_take_profit_repository.get(
            take_profit_two.id
        )
        self.assertEqual(22.5, take_profit_two.take_profit_price)
        self.assertEqual(25, take_profit_two.high_water_mark)
        self.assertEqual(0, take_profit_two.sold_amount)

        # Take profit 3
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )

        self.assertEqual(12.6, take_profit_three.take_profit_price)
        self.assertEqual(14, take_profit_three.high_water_mark)
        self.assertEqual(0, take_profit_three.sold_amount)

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22.4,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 12.5,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        # v9.0 (#431) - ada was fully filled (20), TP1 sold 10, leaving
        # 10 available. TP2 (trailing) triggers when price drops to
        # 22.4, and dot TP3 triggers when price drops to 12.5. Two
        # sell orders are produced.
        self.assertEqual(2, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])

            if "DOT" == order_data["target_symbol"]:
                self.assertEqual(12.5, order_data["price"])
                self.assertEqual(5, order_data["amount"])

    def test_get_triggered_take_profits_orders_with_cancelled_order(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR (filled)
        2. Create a take profit with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a take profit price
            of 22 EUR
        3. Create a take profit with trailing percentage of 10 and
            sell percentage 25 for the trade.
        4. Create a buy order for DOT with amount 20 at 10 EUR (filled)
        5. Create a trailing take profit with percentage of 10 and
            sell percentage 25 for the trade. This is a take profit price
            initially set at 11 EUR
        6. Update the last reported price of ada to 22 EUR, triggering 1
            stop loss orders
        7. Update the last reported price of dot to 14 EUR, triggering 0
            stop loss order
        8. Check the stop loss orders are correct
        9. Update the last reported price of ada to 25 EUR, triggering 0
            stop loss orders
        10. Update the last reported price of dot to 14 EUR, triggering 0
            stop loss order
        11. Check the stop loss orders are correct (0 orders)
        12. Update the last reported price of ada to 22.4 EUR, triggering 1
            stop loss orders
        13. Update the last reported price of dot to 12.5 EUR, triggering 1
            stop loss order
        14. Check the stop loss orders are correct
        15. Fill the ada order with amount 2.5
        16. Cancel the dot order and ada order
        17. Check that the stop losses are active again and partially filled
        """
        order_service = self.app.container.order_service()
        trade_take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "filled": 20,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertIsNone(take_profit_two.take_profit_price)
        self.assertEqual(None, take_profit_two.high_water_mark)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.take_profits))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order_two.id,
            {
                "filled": 20,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )
        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        take_profit_three = trade_service.add_take_profit(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertIsNone(take_profit_three.take_profit_price)
        self.assertEqual(1, len(trade_two.take_profits))

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 11,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_take_profit_orders()

        # Only the ada order should be triggered, because its fixed
        self.assertEqual(1, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(22, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])

        order = order_service.create(sell_order_data[0])
        order_service.update(
            order.id,
            {
                "filled": 10,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = trade_service.get(trade_one_id)
        trade_two = trade_service.get(trade_two_id)

        self.assertEqual(10, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        self.assertEqual(20, trade_two.available_amount)
        self.assertEqual(20, trade_two.amount)
        self.assertEqual("OPEN", trade_two.status)

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 25,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 14,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        # Take profit 2
        take_profit_two = trade_take_profit_repository.get(
            take_profit_two.id
        )
        self.assertEqual(22.5, take_profit_two.take_profit_price)
        self.assertEqual(25, take_profit_two.high_water_mark)
        self.assertEqual(0, take_profit_two.sold_amount)

        # Take profit 3
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )

        self.assertEqual(12.6, take_profit_three.take_profit_price)
        self.assertEqual(14, take_profit_three.high_water_mark)
        self.assertEqual(0, take_profit_three.sold_amount)

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22.4,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 12.5,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(2, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])

            if "DOT" == order_data["target_symbol"]:
                self.assertEqual(12.5, order_data["price"])
                self.assertEqual(5, order_data["amount"])

            else:
                self.assertEqual(22.4, order_data["price"])
                self.assertEqual(5, order_data["amount"])

        for order_data in sell_order_data:
            order_service.create(order_data)

        take_profit_two = trade_take_profit_repository.get(
            take_profit_two.id
        )
        self.assertEqual(22.5, take_profit_two.take_profit_price)
        self.assertEqual(25, take_profit_two.high_water_mark)
        self.assertEqual(5, take_profit_two.sold_amount)

        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )
        self.assertEqual(12.6, take_profit_three.take_profit_price)
        self.assertEqual(14, take_profit_three.high_water_mark)
        self.assertEqual(5, take_profit_three.sold_amount)

        trade_service = self.app.container.trade_service()
        trade_one = trade_service.get(trade_one_id)
        trade_two = trade_service.get(trade_two_id)

        self.assertEqual(5, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        self.assertEqual(15, trade_two.available_amount)
        self.assertEqual(20, trade_two.amount)
        self.assertEqual("OPEN", trade_two.status)

        # Fill the ada sell order with amount 2.5
        ada_sell_order = order_service.find({
            "target_symbol": "ADA",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })
        order_service.update(
            ada_sell_order.id,
            {
                "filled": 2.5,
                "remaining": 2.5,
                "status": OrderStatus.OPEN.value,
            }
        )

        # Cancel the dot order
        dot_order = order_service.find({
            "target_symbol": "DOT",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })

        order_service.update(
            dot_order.id,
            {
                "status": OrderStatus.CANCELED.value,
            }
        )

        # Cancel the ada order
        ada_sell_order = order_service.find({
            "target_symbol": "ADA",
            "trading_symbol": "EUR",
            "order_side": "SELL",
        })

        order_service.update(
            ada_sell_order.id,
            {
                "status": OrderStatus.CANCELED.value,
            }
        )

        trade_one = trade_service.get(trade_one_id)
        trade_two = trade_service.get(trade_two_id)

        self.assertEqual(7.5, trade_one.available_amount)
        self.assertEqual("ADA", trade_one.target_symbol)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        self.assertEqual("DOT", trade_two.target_symbol)
        self.assertEqual(20, trade_two.available_amount)
        self.assertEqual(20, trade_two.amount)
        self.assertEqual("OPEN", trade_two.status)

        take_profit_two = trade_take_profit_repository.get(
            take_profit_two.id
        )
        self.assertEqual(22.5, take_profit_two.take_profit_price)
        self.assertIsNone(take_profit_two.high_water_mark)
        self.assertEqual(2.5, take_profit_two.sold_amount)

        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )
        self.assertEqual(12.6, take_profit_three.take_profit_price)
        self.assertIsNone(take_profit_three.high_water_mark)
        self.assertEqual(0, take_profit_three.sold_amount)

        ada_trade = trade_service.find(
            {"order_id": buy_order_one.id}
        )
        dot_trade = trade_service.find(
            {"order_id": buy_order_two.id}
        )
        dot_position = self.app.container.position_service().find(
            {"symbol": "DOT", "portfolio_id": 1}
        )

        # 20 * 10 = 200
        self.assertEqual(200, dot_position.cost)

        ada_position = self.app.container.position_service().find(
            {"symbol": "ADA", "portfolio_id": 1}
        )
        # 20 * 7.5 = 150
        self.assertEqual(150, ada_position.cost)

        # Check net gain, trade two should have a net gain of 5
        # Dot trade net gain should be 0
        self.assertEqual(0, dot_trade.net_gain)

        # Ada trade net gain should be:
        # First trade (10 * 22) - (10 * 20) = 20
        # Second trade (2.5 * 22.4) - (2.5 * 20) = 6
        # Total = 26
        self.assertEqual(26, ada_trade.net_gain)

    def test_get_triggered_tp_orders_with_partially_filled_orders(self):
        """
        Test for triggered take profit orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a tp with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a tp price
            of 22 EUR
        3. Create a tp with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a tp price
            that will be active at 22
        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing tp with percentage of 10 and
            sell percentage 25 for the trade. This is a tp price
            that will be active at 11 EUR
        6. Fill the ada order with amount 10
        7. Fill the dot order with amount 20
        8. Update the last reported price of ada to 22 EUR, triggering 1
            tp orders
        9. Update the last reported price of dot to 11 EUR, triggering 0
            tp order
        10. Check that the triggered tp orders are correct
        11. Fill the ada sell order with amount 10
        12. Update the last reported price of ada to 25 EUR, triggering 0
            tp orders
        13. Update the last reported price of ada to 22 EUR, triggering 1
            tp orders
        14. Check that no tp orders are triggered, because there is no amount
        """
        order_service = self.app.container.order_service()
        trade_take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        order_service.update(
            buy_order_one.id,
            {
                "filled": 10,
                "remaining": 0,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertIsNone(take_profit_two.take_profit_price)
        self.assertEqual(None, take_profit_two.high_water_mark)
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(2, len(trade_one.take_profits))

        buy_order_two = order_service.create(
            {
                "target_symbol": "DOT",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 10,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CREATED",
            }
        )
        order_service.update(
            buy_order_two.id,
            {
                "filled": 20,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )
        trade_two = self.app.container.trade_service().find(
            {"order_id": buy_order_two.id}
        )
        trade_two_id = trade_two.id
        take_profit_three = trade_service.add_take_profit(
            trade_two,
            10,
            True,
            sell_percentage=25,
        )
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )
        trade_two = trade_service.get(trade_two_id)
        self.assertIsNone(take_profit_three.take_profit_price)
        self.assertEqual(1, len(trade_two.take_profits))

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 11,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        sell_order_data = trade_service.get_triggered_take_profit_orders()

        # Only the ada order should be triggered, because its fixed
        self.assertEqual(1, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(22, order_data["price"])
            # v9.0 (#431) - ada trade has amount 10 (partial fill),
            # TP1 sells 50% of 10 = 5.
            self.assertEqual(5, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])

        order = order_service.create(sell_order_data[0])
        order_service.update(
            order.id,
            {
                "filled": 5,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = trade_service.get(trade_one_id)
        trade_two = trade_service.get(trade_two_id)

        self.assertEqual(5, trade_one.available_amount)
        self.assertEqual(10, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        self.assertEqual(20, trade_two.available_amount)
        self.assertEqual(20, trade_two.amount)
        self.assertEqual("OPEN", trade_two.status)

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 25,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        trade_two = trade_service.update(
            trade_two_id,
            {
                "last_reported_price": 14,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        # Take profit 2
        take_profit_two = trade_take_profit_repository.get(
            take_profit_two.id
        )
        self.assertEqual(22.5, take_profit_two.take_profit_price)
        self.assertEqual(25, take_profit_two.high_water_mark)
        self.assertEqual(0, take_profit_two.sold_amount)

        # Take profit 3
        take_profit_three = trade_take_profit_repository.get(
            take_profit_three.id
        )

        self.assertEqual(12.6, take_profit_three.take_profit_price)
        self.assertEqual(14, take_profit_three.high_water_mark)
        self.assertEqual(0, take_profit_three.sold_amount)

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(0, len(sell_order_data))

        trade_one = trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22.4,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        # v9.0 (#431) - trade still has 5 units available (10 - 5 sold
        # by TP1). Trailing TP2 at 22.5 triggers when price drops to
        # 22.4, producing one sell order.
        self.assertEqual(1, len(sell_order_data))

    def test_deactivation_of_take_profits_when_stop_losses_are_triggered(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a take profit with a trailing percentage of 10 and
            sell percentage 25 for the trade.

            The first take profit will trigger at 22 EUR, and the second
            take profit will set its high water mark and take profit price at 22 EUR, and only trigger if the price goes down from take profit price.

        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct

        """
        order_service = self.app.container.order_service()
        trade_take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=100,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )

        # Update the last reported price of ada to 17 EUR, triggering 1
        # stop loss order
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 17,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        order_service.check_pending_orders()
        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(1, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(17, order_data["price"])
            self.assertEqual(20, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)
            self.assertEqual('OPEN', trade_service.get(trade_one_id).status)
            order_service.update(sell_order.id, {
                'filled': sell_order.amount, 'remaining': 0, 'status': 'CLOSED',
            })

        # Trade should be closed
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(0, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("CLOSED", trade_one.status)

        # All stop losses should be deactivated
        for stop_loss in trade_one.stop_losses:
            self.assertFalse(stop_loss.active)

        # All take profits should be deactivated
        for take_profit in trade_one.take_profits:
            self.assertFalse(take_profit.active)

    def test_deactivation_of_stop_losses_when_take_profits_are_triggered(self):
        """
        Test for triggered stop loss orders:

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 50 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a take profit with a trailing percentage of 10 and
            sell percentage 25 for the trade.

            The first take profit will trigger at 22 EUR, and the second
            take profit will set its high water mark and take profit price at 22 EUR, and only trigger if the price goes down from take profit price.

        4. Create a buy order for DOT with amount 20 at 10 EUR
        5. Create a trailing stop loss with percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 7 EUR
        6. Update the last reported price of ada to 17 EUR, triggering 2
            stop loss orders
        7. Update the last reported price of dot to 7 EUR, triggering 1
            stop loss order
        8. Check that the triggered stop loss orders are correct

        """
        order_service = self.app.container.order_service()
        trade_take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=100,
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )

        # Update the last reported price of ada to 17 EUR, triggering 1
        # stop loss order
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        order_service.check_pending_orders()
        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(1, len(sell_order_data))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(22, order_data["price"])
            self.assertEqual(20, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)
            self.assertEqual('OPEN', trade_service.get(trade_one_id).status)
            order_service.update(sell_order.id, {
                'filled': sell_order.amount, 'remaining': 0, 'status': 'CLOSED',
            })

        # Trade should be closed
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(0, trade_one.remaining)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("CLOSED", trade_one.status)

        # All stop losses should be deactivated
        for stop_loss in trade_one.stop_losses:
            self.assertFalse(stop_loss.active)

        # All take profits should be deactivated
        for take_profit in trade_one.take_profits:
            self.assertFalse(take_profit.active)

    def test_update_stop_losses_trailing_price_increase(self):
        """
        Test if the stop losses are triggered correctly when the last reported
        price is updated. This test will check for both fixed and trailing
        stop losses if they are triggered correctly and also if the high water
        mark is updated correctly.

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 10 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Update the last reported price of ada to 21 EUR, triggering 0
            stop loss orders. The trailing stop loss should be updated to
            19.8 EUR. Both stop losses should have their high water mark
            set to 21 EUR
        5. Update the last reported price of ada to 22 EUR. The trailing
            stop loss should be updated to 20 EUR, and the fixed stop loss
            should not be triggered. Both stop losses should have their
            high water mark set to 22 EUR.
        """
        order_service = self.app.container.order_service()
        stop_loss_repository = self.app.container.\
            trade_stop_loss_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)

        # Create a stop loss with a trailing percentage of 10 and
        # sell percentage 25 for the trade.
        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)
        self.assertEqual(20, stop_loss_two.high_water_mark)

        # Update the last reported price of ada to 21 EUR, triggering 0
        # stop loss orders. The trailing stop loss should be updated to
        # 18.9. Both stop losses should have their high water mark
        # set to 21 EUR

        first_time = datetime(2023, 12, 14, 22, 30, tzinfo=timezone.utc)
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 21,
                "last_reported_price_date": first_time,
            }
        )

        stop_loss_one = stop_loss_repository.get(
            stop_loss_one.id
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        self.assertEqual(21, stop_loss_one.high_water_mark)

        stop_loss_two = stop_loss_repository.get(
            stop_loss_two.id
        )
        self.assertAlmostEqual(18.9, stop_loss_two.stop_loss_price)
        self.assertEqual(21, stop_loss_two.high_water_mark)
        self.assertEqual(
            datetime.fromisoformat(stop_loss_two.high_water_mark_date),
            first_time,
        )

        price_time = datetime(2023, 12, 14, 22, 45, tzinfo=timezone.utc)
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": price_time,
            }
        )

        stop_loss_one = stop_loss_repository.get(
            stop_loss_one.id
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)
        self.assertEqual(22, stop_loss_one.high_water_mark)

        stop_loss_two = stop_loss_repository.get(
            stop_loss_two.id
        )
        self.assertAlmostEqual(19.8, stop_loss_two.stop_loss_price)
        self.assertEqual(22, stop_loss_two.high_water_mark)
        self.assertEqual(
            datetime.fromisoformat(stop_loss_two.high_water_mark_date),
            price_time,
        )

    def test_update_latest_price_and_take_profits(self):
        """
        Test if the stop losses are triggered correctly when the last reported
        price is updated. This test will check for both fixed and trailing
        stop losses if they are triggered correctly and also if the high water
        mark is updated correctly.

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 10 and
            sell percentage 10 for the trade. This is a stop loss price
            of 18 EUR
        3. Create a stop loss with trailing percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            initially set at 18 EUR
        4. Update the last reported price of ada to 21 EUR, triggering 0
            stop loss orders. The trailing stop loss should be updated to
            19.8 EUR. Both stop losses should have their high water mark
            set to 21 EUR
        5. Update the last reported price of ada to 22 EUR. The trailing
            stop loss should be updated to 20 EUR, and the fixed stop loss
            should not be triggered. Both stop losses should have their
            high water mark set to 22 EUR.
        """
        order_service = self.app.container.order_service()
        take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=25,
        )
        self.assertEqual(22, take_profit_one.take_profit_price)

        # Create a stop loss with a trailing percentage of 10 and
        # sell percentage 25 for the trade.
        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            True,
            sell_percentage=25,
        )
        self.assertIsNone(take_profit_two.take_profit_price)
        self.assertIsNone(take_profit_two.high_water_mark)

        # Update the last reported price of ada to 21 EUR, triggering 0
        # stop loss orders. The trailing stop loss should be updated to
        # 18.9. Both stop losses should have their high water mark
        # set to 21 EUR

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 21,
                "last_reported_price_datetime": datetime(
                    2023, 12, 14, 22, 30, tzinfo=timezone.utc
                ),
            }
        )

        take_profit_one = take_profit_repository.get(
            take_profit_one.id
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        # Price 21 < threshold 22, so high_water_mark not set yet
        self.assertIsNone(take_profit_one.high_water_mark)

        take_profit_two = take_profit_repository.get(
            take_profit_two.id
        )

        # Price 21 < initial threshold 22, so still None
        self.assertIsNone(take_profit_two.take_profit_price)
        self.assertIsNone(take_profit_two.high_water_mark)

        price_time = datetime(2023, 12, 14, 22, 45, tzinfo=timezone.utc)
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 25,
                "last_reported_price_datetime": price_time,
            }
        )

        take_profit_one = take_profit_repository.get(
            take_profit_one.id
        )
        self.assertEqual(22, take_profit_one.take_profit_price)
        self.assertEqual(25, take_profit_one.high_water_mark)

        take_profit_two = take_profit_repository.get(
            take_profit_two.id
        )
        self.assertAlmostEqual(22.5, take_profit_two.take_profit_price)
        self.assertEqual(25, take_profit_two.high_water_mark)
        self.assertEqual(
            datetime.fromisoformat(take_profit_two.high_water_mark_date),
            price_time,
        )

    def test_add_stop_loss_100_percent_and_take_profit_sell(self):
        """
        Test if the stop loss is triggered correctly and scaled down if
        the take profits are triggered before the stop loss.

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a take profit with fixed percentage of 5 and
            sell percentage 25 for the trade. This is a tp price
            of 21 EUR
        3. Create a take profit with fixed percentage of 10 and
            sell percentage 25 for the trade. This is a tp price
            of 22 EUR
        4. Create a stop loss with fixed percentage of 10 and
            sell percentage 100 for the trade. This is a stop loss price
            of 18 EUR
        5. Update the last reported price of ada to 21 EUR, triggering 1
            tp orders
        6. Update the last reported price of ada to 22 EUR, triggering 1
            tp orders
        7. Update the last reported price of ada to 18 EUR, triggering 1
            stop loss order
        8. Check that the triggered tp orders are correct
        """

        order_service = self.app.container.order_service()
        take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        stop_loss_repository = self.app.container.\
            trade_stop_loss_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            5,
            False,
            sell_percentage=25,
        )
        self.assertEqual(21, take_profit_one.take_profit_price)

        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=25,
        )
        self.assertEqual(22, take_profit_two.take_profit_price)

        # Create a stop loss with a trailing percentage of 10 and
        # sell percentage 100 for the trade.
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=100,
        )
        self.assertEqual(18, stop_loss_one.stop_loss_price)

        order_service.check_pending_orders()

        # Update the last reported price of ada to 21 EUR, triggering 0
        # stop loss orders. Both stop losses should have their high water mark
        # set to 21 EUR

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 21,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        take_profit_one = take_profit_repository.get(
            take_profit_one.id
        )
        self.assertEqual(21, take_profit_one.take_profit_price)

        take_profit_two = take_profit_repository.get(
            take_profit_two.id
        )

        self.assertEqual(22, take_profit_two.take_profit_price)

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 25,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(2, len(sell_order_data[0]['take_profits']))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(25, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)

        # Trigger the stop loss
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 18,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(1, len(sell_order_data))

        # Amount should be 10 not 20 (100%), because the take
        # profits have been triggered before the stop loss
        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(18, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)

        stop_loss_one = stop_loss_repository.get(
            stop_loss_one.id
        )
        self.assertFalse(stop_loss_one.active)

    def test_add_stop_loss_and_take_profit_sell_100_percent(self):
        """
        Test if the stop loss is triggered correctly and scaled down if
        the take profits are triggered before the stop loss.

        1. Create a buy order for ADA with amount 20 at 20 EUR
        2. Create a stop loss with fixed percentage of 5 and
            sell percentage 25 for the trade. This is a stop loss price
            of 19 EUR
        3. Create a stop loss with fixed percentage of 10 and
            sell percentage 25 for the trade. This is a stop loss price
            of 18 EUR
        4. Create a take profit with fixed percentage of 5 and
            sell percentage 100 for the trade. This is a tp price
            of 21 EUR
        5. Update the last reported price of ada to 18 EUR, triggering 2
            stop loss orders
        6. Update the last reported price of ada to 21 EUR, triggering 1
            tp orders
        """

        order_service = self.app.container.order_service()
        take_profit_repository = self.app.container.\
            trade_take_profit_repository()
        stop_loss_repository = self.app.container.\
            trade_stop_loss_repository()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "filled": 20,
                "remaining": 0,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            5,
            False,
            sell_percentage=25,
        )
        self.assertEqual(19, stop_loss_one.stop_loss_price)

        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=25,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)

        # Create a take profit with a trailing percentage of 10 and
        # sell percentage 100 for the trade.
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            5,
            False,
            sell_percentage=100,
        )
        self.assertEqual(21, take_profit_one.take_profit_price)

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 18,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        order_service.check_pending_orders()

        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(2, len(sell_order_data[0]['stop_losses']))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(18, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)

        # Trigger the take profit
        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 21,
                "last_reported_price_datetime": datetime.now(),
            }
        )

        order_service.check_pending_orders()
        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(1, len(sell_order_data))

        # Amount should be 10 not 20 (100%), because the take
        # profits have been triggered before the stop loss
        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(21, order_data["price"])
            self.assertEqual(10, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)

        take_profit_one = take_profit_repository.get(
            take_profit_one.id
        )
        self.assertFalse(take_profit_one.active)

    @patch("investing_algorithm_framework.services.data_providers.DataProviderService."
            "get_ticker_data")
    def test_trade_net_gain_when_stop_loss_order_canceled(
        self, mock_get_ticker_data
    ):
        mock_get_ticker_data.return_value = {
            "ask": 18,
            "bid": 17.5,
        }
        order_service = self.app.container.order_service()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "filled": 20,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        stop_loss_one = trade_service.add_stop_loss(
            trade_one,
            5,
            False,
            sell_percentage=50,
        )
        self.assertEqual(19, stop_loss_one.stop_loss_price)

        stop_loss_two = trade_service.add_stop_loss(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(18, stop_loss_two.stop_loss_price)

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 18,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        order_service.check_pending_orders()

        sell_order_data = trade_service.get_triggered_stop_loss_orders()
        self.assertEqual(2, len(sell_order_data[0]['stop_losses']))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(18, order_data["price"])
            self.assertEqual(20, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)

        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(0, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)
        self.assertEqual(0, trade_one.net_gain)

        # Check that the take profits are triggered and not active anymore.
        # Cancel all orders
        open_orders = order_service.get_all(
            {
                "order_side": OrderSide.SELL.value,
                "status": OrderStatus.OPEN.value,
                "portfolio_id": 1
            }
        )

        portfolio = self.app.context.get_portfolio()
        portfolio_provider_lookup = self.app.container.portfolio_provider_lookup()
        portfolio_provider = portfolio_provider_lookup.get_portfolio_provider(
            portfolio.market
        )
        portfolio_provider.set_orders_to_closed = False
        portfolio_provider.order_amount_filled = 0
        portfolio_provider.status = OrderStatus.OPEN.value

        for order in open_orders:
            order_service.cancel_order(order)

        # Check that available amount is back to 20 and the status is open
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(20, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        # Check that the stop losses are active again
        for stop_loss in trade_one.stop_losses:
            self.assertTrue(stop_loss.active)
            self.assertIsNone(stop_loss.sell_prices)

    @patch("investing_algorithm_framework.services.data_providers.DataProviderService."
            "get_ticker_data")
    def test_trade_net_gain_when_take_profit_order_canceled(
        self, mock_get_ticker_data
    ):
        mock_get_ticker_data.return_value = {
            "ask": 22,
            "bid": 21.5,
        }
        order_service = self.app.container.order_service()
        buy_order_one = order_service.create(
            {
                "target_symbol": "ADA",
                "trading_symbol": "EUR",
                "amount": 20,
                "order_side": "BUY",
                "price": 20,
                "order_type": "LIMIT",
                "portfolio_id": 1,
                "status": "CLOSED",
            }
        )
        order_service.update(
            buy_order_one.id,
            {
                "filled": 20,
                "remaining": 0,
                "status": OrderStatus.CLOSED.value,
            }
        )

        trade_service = self.app.container.trade_service()
        trade_one = self.app.container.trade_service().find(
            {"order_id": buy_order_one.id}
        )
        trade_one_id = trade_one.id
        take_profit_one = trade_service.add_take_profit(
            trade_one,
            5,
            False,
            sell_percentage=50,
        )
        self.assertEqual(21, take_profit_one.take_profit_price)

        take_profit_two = trade_service.add_take_profit(
            trade_one,
            10,
            False,
            sell_percentage=50,
        )
        self.assertEqual(22, take_profit_two.take_profit_price)

        trade_service.update(
            trade_one_id,
            {
                "last_reported_price": 22,
                "last_reported_price_datetime": datetime.now(),
            }
        )
        order_service.check_pending_orders()

        sell_order_data = trade_service.get_triggered_take_profit_orders()
        self.assertEqual(2, len(sell_order_data[0]['take_profits']))

        for order_data in sell_order_data:
            self.assertEqual("SELL", order_data["order_side"])
            self.assertEqual("EUR", order_data["trading_symbol"])
            self.assertEqual(1, order_data["portfolio_id"])
            self.assertEqual("LIMIT", order_data["order_type"])
            self.assertEqual(22, order_data["price"])
            self.assertEqual(20, order_data["amount"])
            self.assertEqual("ADA", order_data["target_symbol"])
            sell_order = order_service.create(order_data)

        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(0, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)
        self.assertEqual(0, trade_one.net_gain)

        # Check that the take profits are triggered and not active anymore.
        # Cancel all orders
        open_orders = order_service.get_all(
            {
                "order_side": OrderSide.SELL.value,
                "status": OrderStatus.OPEN.value,
                "portfolio_id": 1
            }
        )

        portfolio = self.app.context.get_portfolio()
        portfolio_provider_lookup = self.app.container.portfolio_provider_lookup()
        portfolio_provider = portfolio_provider_lookup.get_portfolio_provider(
            portfolio.market
        )
        portfolio_provider.set_orders_to_closed = False
        portfolio_provider = portfolio_provider_lookup.get_portfolio_provider(
            portfolio.market
        )
        portfolio_provider.set_orders_to_closed = False
        portfolio_provider.order_amount_filled = 0
        portfolio_provider.status = OrderStatus.OPEN.value

        for order in open_orders:
            order_service.cancel_order(order)

        # Check that available amount is back to 20 and the status is open
        trade_one = trade_service.get(trade_one_id)
        self.assertEqual(20, trade_one.available_amount)
        self.assertEqual(20, trade_one.amount)
        self.assertEqual("OPEN", trade_one.status)

        # Check that the stop losses are active again
        for take_profit in trade_one.take_profits:
            self.assertTrue(take_profit.active)
            self.assertIsNone(take_profit.sell_prices)
