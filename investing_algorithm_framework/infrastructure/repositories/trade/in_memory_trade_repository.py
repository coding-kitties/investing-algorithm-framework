"""Opt-in native-backed trade repository for standalone backtests."""

from copy import deepcopy
from datetime import timezone

from investing_algorithm_framework.domain import (
    OperationalException, Trade, TradeStatus,
)
from investing_algorithm_framework.domain.trade_repository import (
        TradeQuery, TradeRepository,
)
from ..in_memory_repository import NativeInMemoryRepository


class InMemoryTradeRepository(NativeInMemoryRepository, TradeRepository):
    """Index trades by status; resolve portfolio filters through positions."""

    model = Trade
    model_accepts_id = True
    filters = TradeQuery.__annotations__
    index_field = 'status'
    not_found = 'The requested trade was not found'

    def __init__(self, positions=None):
        super().__init__()
        self._positions = positions

    def _normalize(self, fields):
        if fields.get('status') is not None:
            fields['status'] = TradeStatus.from_value(fields['status']).value
        return fields

    def _query(self, query_params):
        filters = super()._query(query_params)
        if 'portfolio_id' in filters:
            if self._positions is None:
                raise ValueError('portfolio_id requires a position repository')
            portfolio_id = filters.pop('portfolio_id')
            filters['position_ids'] = {
                    position.id for position in self._positions.get_all({
                            'portfolio': portfolio_id,
                    })
            }
        return filters

    @staticmethod
    def _utc(date):
        if date.tzinfo is None:
            return date.replace(tzinfo=timezone.utc)
        return date

    def _matches(self, value, filters):
        for key, expected in filters.items():
            if key == 'position_ids':
                if not any(
                    order.position_id in expected for order in value.orders
                ):
                    return False
            elif key == 'order_id':
                if not any(order.id == expected for order in value.orders):
                    return False
            elif key == 'opened_at_gte':
                opened_at = value.opened_at
                if opened_at is None:
                    return False
                if self._utc(opened_at) < self._utc(expected):
                    return False
            elif getattr(value, key) != expected:
                return False
        return True

    def add_order_to_trade(self, trade, order):
        """Attach a snapshot of a persisted order by ID, without duplicates."""
        stored = self.get(trade.id)
        if order.id is None:
            raise OperationalException('Cannot attach an order without an ID')
        if all(existing.id != order.id for existing in stored.orders):
            stored.orders = [*stored.orders, deepcopy(order)]
            return self._put(stored)
        return stored
