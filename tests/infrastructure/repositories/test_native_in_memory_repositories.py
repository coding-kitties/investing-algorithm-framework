from datetime import datetime, timedelta, timezone
from unittest import TestCase

from investing_algorithm_framework.domain import OperationalException
from investing_algorithm_framework.infrastructure.repositories.order import (
    InMemoryOrderRepository,
)
from investing_algorithm_framework.infrastructure.repositories.portfolio \
    import InMemoryPortfolioRepository
from investing_algorithm_framework.infrastructure.repositories.position \
    import InMemoryPositionRepository, InMemoryPositionSnapshotRepository
from investing_algorithm_framework.infrastructure.repositories.trade import (
    InMemoryTradeRepository,
)


class TestNativeInMemoryRepositories(TestCase):
    def setUp(self):
        try:
            self.orders = InMemoryOrderRepository()
        except ImportError as exc:
            self.skipTest(str(exc))
        self.positions = InMemoryPositionRepository(orders=self.orders)
        self.portfolios = InMemoryPortfolioRepository(positions=self.positions)
        self.trades = InMemoryTradeRepository(positions=self.positions)

    def test_position_snapshot_index_and_detached_crud(self):
        snapshots = InMemoryPositionSnapshotRepository()
        first = snapshots.create(dict(
            symbol='BTC', amount=2, cost=10, portfolio_snapshot_id=1,
        ))
        other = snapshots.create(dict(symbol='ETH', portfolio_snapshot_id=2))
        first.amount = 99
        self.assertEqual(snapshots.find({'portfolio_snapshot': 1}).amount, 2)
        self.assertEqual(snapshots.count({'portfolio_snapshot': 2}), 1)

        snapshots.update(first.id, {'portfolio_snapshot_id': 2})
        self.assertFalse(snapshots.exists({'portfolio_snapshot': 1}))
        self.assertEqual([row.id for row in snapshots.get_all({
            'portfolio_snapshot': 2,
        })], [first.id, other.id])
        self.assertEqual(snapshots.delete(first.id).id, first.id)
        self.assertEqual(snapshots.count({'portfolio_snapshot': 2}), 1)

    def test_relationship_filters_and_detached_trade_orders(self):
        first = self.portfolios.create(dict(
            identifier='DEMO', trading_symbol='EUR', net_size=100,
            unallocated=100, initial_balance=100, market='binance',
        ))
        position = self.positions.create(dict(
            symbol='BTC', portfolio_id=first.id, amount=2,
        ))
        order = self.orders.create(dict(
            target_symbol='BTC', trading_symbol='EUR', amount=2,
            order_side='BUY', order_type='MARKET', position_id=position.id,
        ))
        opened = datetime(2024, 1, 1, tzinfo=timezone.utc)
        trade = self.trades.create(dict(
            orders=[], target_symbol='BTC', trading_symbol='EUR',
            closed_at=None, opened_at=opened, open_price=10, amount=2,
            available_amount=2, cost=20, remaining=0, filled_amount=2,
            status='OPEN',
        ))
        self.assertEqual(self.portfolios.find(dict(
            market='bInAnCe', identifier='demo', position=position.id,
        )).id, first.id)
        self.assertEqual(self.positions.find(dict(
            order_id=order.id, portfolio=first.id, amount_gt=1,
            amount_gte=2, amount_lt=3, amount_lte=2,
        )).id, position.id)
        self.assertFalse(self.positions.exists({'order_id': order.id + 100}))
        self.assertFalse(self.portfolios.exists({
            'position': position.id + 100,
        }))
        self.assertFalse(self.trades.exists({'order_id': order.id}))
        attached = self.trades.add_order_to_trade(trade, order)
        self.trades.add_order_to_trade(trade, order)
        attached.orders[0].amount = 100
        found = self.trades.find(dict(
            order_id=order.id, portfolio_id=first.id, status='open',
            opened_at_gte=opened.replace(tzinfo=None), target_symbol='BTC',
            trading_symbol='EUR',
        ))
        self.assertEqual([item.amount for item in found.orders], [2])
        self.assertFalse(self.trades.exists({
            'opened_at_gte': opened + timedelta(microseconds=1),
        }))
        self.trades.update(trade.id, {'status': 'CLOSED'})
        self.assertEqual(self.trades.count({'status': 'OPEN'}), 0)
        self.assertEqual(self.trades.count({'status': 'CLOSED'}), 1)
        self.assertEqual(self.trades.delete(trade.id).id, trade.id)
        with self.assertRaises(OperationalException):
            self.trades.get(trade.id)
        self.portfolios.update(first.id, {'market': 'kraken'})
        self.assertFalse(self.portfolios.exists({'market': 'binance'}))
        self.assertEqual(self.portfolios.count({'market': 'kraken'}), 1)
        self.assertEqual(self.portfolios.delete(first.id).id, first.id)

    def test_position_crud_preserves_index_and_rejects_duplicates(self):
        fields = {'symbol': 'ETH', 'portfolio_id': 7, 'amount': 3}
        self.assertIsNone(self.positions.create(fields, save=False).id)
        position = self.positions.create({**fields, 'id': 10})
        with self.assertRaises(OperationalException):
            self.positions.create({**fields, 'id': 10})
        second = self.positions.create(fields)
        self.assertEqual(second.id, 11)
        self.positions.update(position.id, {'portfolio_id': 8})
        self.assertEqual(self.positions.count({'portfolio': 7}), 1)
        self.assertEqual(self.positions.count({'portfolio': 8}), 1)
        self.assertEqual(self.positions.delete(position.id).id, position.id)
        self.assertEqual(self.positions.count({'portfolio': 8}), 0)
